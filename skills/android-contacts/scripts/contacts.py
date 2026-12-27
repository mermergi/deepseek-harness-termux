#!/data/data/com.termux/files/usr/bin/python3
"""Contacts & call log helper for this Termux device, via the Contacts app's AppFunctions.

Calls `cmd app_function execute-app-function --package com.android.contacts`.
Function ids span three prefix groups:
  com.android.contacts.tool.ContactsSearchFunctions#searchContacts
  com.android.contacts.tool.ContactsManageFunctions#searchPhoneLocation | manageContacts | ...
  com.android.contacts.tool.CallLogFunctions#callLogList
Verified live on this device 2026-12-24.
"""

import argparse
import json
import re
import subprocess
import sys

PKG = "com.android.contacts"
SEARCH = "com.android.contacts.tool.ContactsSearchFunctions#"
MANAGE = "com.android.contacts.tool.ContactsManageFunctions#"
CALLLOG = "com.android.contacts.tool.CallLogFunctions#"

_READY = False


def device_ready():
    global _READY
    if _READY:
        return True
    out = subprocess.run(["adb", "devices"], capture_output=True, text=True, timeout=20).stdout
    if re.search(r"^\S+\s+device$", out, re.M):
        _READY = True
        return True
    subprocess.run(["adb-auto"], capture_output=True, text=True, timeout=30)
    out = subprocess.run(["adb", "devices"], capture_output=True, text=True, timeout=20).stdout
    _READY = bool(re.search(r"^\S+\s+device$", out, re.M))
    return _READY


def die(msg):
    print("ERROR: " + msg, file=sys.stderr)
    sys.exit(1)


def _unwrap(v):
    if isinstance(v, list):
        if len(v) == 1:
            return _unwrap(v[0])
        return [_unwrap(x) for x in v]
    if isinstance(v, dict):
        return {k: _unwrap(x) for k, x in v.items()}
    return v


def app_function(fid, params, timeout=60):
    if not device_ready():
        die("adb device unavailable; run adb-auto manually")
    shell_cmd = ("cmd app_function execute-app-function --package " + PKG
                 + " --function " + json.dumps(fid)
                 + " --parameters " + json.dumps(json.dumps(params, ensure_ascii=False), ensure_ascii=False))
    proc = subprocess.run(["adb", "shell", shell_cmd], capture_output=True, text=True, timeout=timeout)
    text = (proc.stdout or "") + (proc.stderr or "")
    if "Error executing app function" in text or "AppFunctionException" in text:
        die(text.strip()[:600])
    try:
        data = json.loads(text)
    except json.JSONDecodeError:
        die("unexpected output: " + text.strip()[:400])
    return _unwrap(data.get("androidAppfunctionsReturnValue"))


def cmd_search(args):
    r = app_function(SEARCH + "searchContacts", {"query": args.query})
    # count>1 yields a list; count==1 is a single dict (unwrapped)
    if isinstance(r, dict) and isinstance(r.get("contacts"), dict):
        cs = [r["contacts"]]
    else:
        cs = r.get("contacts") if isinstance(r, dict) else None
    print(json.dumps({"status": r.get("status") if isinstance(r, dict) else None,
                      "count": r.get("count") if isinstance(r, dict) else None,
                      "contacts": cs}, ensure_ascii=False, indent=1))


def cmd_calllog(args):
    params = {}
    if args.limit is not None: params["limit"] = args.limit
    if args.query: params["query"] = args.query
    if args.type: params["type"] = args.type
    if args.start: params["startDate"] = args.start
    if args.end: params["endDate"] = args.end
    r = app_function(CALLLOG + "callLogList", params)
    print(json.dumps(r, ensure_ascii=False, indent=1))


def cmd_location(args):
    r = app_function(MANAGE + "searchPhoneLocation", {"phoneNumber": args.phone})
    print(json.dumps(r, ensure_ascii=False))


def cmd_manage(args):
    if not args.yes:
        die("manageContacts writes contacts; confirm with the user then pass --yes")
    params = {"action": args.action}
    for k in ("contactId", "name", "phone", "oldPhone", "deletePhone", "email",
              "oldEmail", "deleteEmail", "company", "title", "nickname"):
        v = getattr(args, k, None)
        if v is not None:
            params[k] = v
    r = app_function(MANAGE + "manageContacts", params)
    print(json.dumps(r, ensure_ascii=False, indent=1))


def cmd_dedupe(args):
    if not args.yes:
        die("contactsAutoMergeDuplicate deletes duplicate contacts; confirm with the user then pass --yes")
    r = app_function(MANAGE + "contactsAutoMergeDuplicate", {})
    print(json.dumps(r, ensure_ascii=False, indent=1))


def main():
    p = argparse.ArgumentParser(description=__doc__)
    sub = p.add_subparsers(dest="cmd", required=True)

    s = sub.add_parser("search", help="searchContacts by name/pinyin/phone/email/company/title")
    s.add_argument("query")
    s.set_defaults(fn=cmd_search)

    c = sub.add_parser("calllog", help="callLogList (recent call log)")
    c.add_argument("--limit", type=int)
    c.add_argument("--query", help="number or contact name")
    c.add_argument("--type", choices=["incoming", "outgoing", "missed"])
    c.add_argument("--start", help="YYYY-MM-DD or YYYY-MM-DD HH:mm")
    c.add_argument("--end")
    c.set_defaults(fn=cmd_calllog)

    l = sub.add_parser("location", help="searchPhoneLocation (number attribution, offline)")
    l.add_argument("--phone", required=True)
    l.set_defaults(fn=cmd_location)

    m = sub.add_parser("manage", help="manageContacts create/update (needs --yes)")
    m.add_argument("--action", choices=["create", "update"], required=True)
    m.add_argument("--contact-id", dest="contactId", type=int)
    m.add_argument("--name"); m.add_argument("--phone"); m.add_argument("--old-phone", dest="oldPhone")
    m.add_argument("--delete-phone", dest="deletePhone"); m.add_argument("--email")
    m.add_argument("--old-email", dest="oldEmail"); m.add_argument("--delete-email", dest="deleteEmail")
    m.add_argument("--company"); m.add_argument("--title"); m.add_argument("--nickname")
    m.add_argument("--yes", action="store_true")
    m.set_defaults(fn=cmd_manage)

    d = sub.add_parser("dedupe", help="contactsAutoMergeDuplicate (needs --yes)")
    d.add_argument("--yes", action="store_true")
    d.set_defaults(fn=cmd_dedupe)

    args = p.parse_args()
    args.fn(args)


if __name__ == "__main__":
    main()
