#!/data/data/com.termux/files/usr/bin/python3
"""SMS helper for this Termux device, via the SMS app's AppFunctions.

Calls `cmd app_function execute-app-function --package com.android.mms`.
Exposed functions:
  * readSms returns SIM simSlot, message type (SMS/MMS/RCS), date filter,
    keyword filter, per-type limit;
  * sendSms accepts an explicit simSlot (1 or 2);
  * queryContactName resolves a number via the yellow-page / risk DB;
  * markAllAsRead / toggleSetting are also exposed.

Parameter types: unlike the calendar AppFunctions, `limit` and `simSlot`
are INTEGERS here (`isNullable` true for simSlot) -- pass numbers, not strings.
Verified live on this device 2026-12-24.
"""

import argparse
import json
import re
import subprocess
import sys

PKG = "com.android.mms"
FN = "com.android.mms.osbot.appfunction.functions.MmsAppFunctions#"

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


def app_function(name, params, timeout=60):
    if not device_ready():
        die("adb device unavailable; run adb-auto manually")
    shell_cmd = ("cmd app_function execute-app-function --package " + PKG
                 + " --function " + json.dumps(FN + name)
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


# ---------------- read ----------------

def cmd_read(args):
    params = {"folder": args.folder, "limit": args.limit}
    if args.types:
        params["messageTypes"] = args.types
    if args.phone:
        params["phoneNumber"] = args.phone
    if args.keyword:
        params["keyword"] = args.keyword
    if args.sim_slot:
        params["simSlot"] = args.sim_slot
    if args.start:
        params["startDate"] = args.start
    if args.end:
        params["endDate"] = args.end
    r = app_function("readSms", params)
    text = r.get("message") if isinstance(r, dict) else r
    if args.json:
        print(json.dumps(parse_read_text(text), ensure_ascii=False, indent=1))
    else:
        print(text)
    return r


LINE_RE = re.compile(
    r"^\s*\d+\.\s+\(id:(\d+)\)(?:\[(SIM\d|NO_SIM)\])?(?:\[([A-Za-z]+)\])?\[([\d\- :]+)\] "
    r"(?:received|sent) from/to (.*?): (.*)$")


def parse_read_text(text):
    """Parse readSms message text into structured rows (best effort)."""
    rows = []
    for line in (text or "").splitlines():
        m = LINE_RE.match(line)
        if not m:
            continue
        rows.append({"id": int(m.group(1)), "simSlot": m.group(2) or "",
                     "type": m.group(3) or "", "time": m.group(4).strip(),
                     "address": m.group(5).strip(), "body": m.group(6).strip()})
    return {"count": len(rows), "messages": rows}


def cmd_contact(args):
    r = app_function("queryContactName", {"phoneNumber": args.phone})
    print(json.dumps(r, ensure_ascii=False))
    return r


# ---------------- write ----------------

def cmd_send(args):
    if not args.yes:
        die("sendSms is a real outbound SMS (may cost money); confirm with the user then pass --yes")
    params = {"phoneNumber": args.phone, "message": args.message}
    if args.sim_slot is not None:
        if args.sim_slot not in (1, 2):
            die("--sim-slot must be 1 or 2")
        params["simSlot"] = args.sim_slot
    r = app_function("sendSms", params)
    print(json.dumps(r, ensure_ascii=False))
    print("(verify: sms.py read --folder sent --limit 5)")
    return r


def cmd_mark_read(args):
    if not args.yes:
        die("markAllAsRead changes every message to read; pass --yes after confirming")
    r = app_function("markAllAsRead", {})
    print(json.dumps(r, ensure_ascii=False))
    return r


def cmd_setting(args):
    if not args.yes:
        die("toggleSetting changes an SMS setting; pass --yes after confirming")
    params = {"settingKey": args.key}
    if args.value is not None:
        params["value"] = args.value
    r = app_function("toggleSetting", params)
    print(json.dumps(r, ensure_ascii=False))
    return r


def main():
    p = argparse.ArgumentParser(description=__doc__)
    sub = p.add_subparsers(dest="cmd", required=True)

    rd = sub.add_parser("read", help="readSms: list messages")
    rd.add_argument("--folder", choices=["inbox", "sent", "all"], default="all")
    rd.add_argument("--types", help="sms,mms,rcs (default all)")
    rd.add_argument("--phone", help="filter by number (fuzzy)")
    rd.add_argument("--keyword", help="filter by body keyword")
    rd.add_argument("--limit", type=int, default=10)
    rd.add_argument("--sim-slot", type=int, choices=[1, 2])
    rd.add_argument("--start", help="yyyy-MM-dd")
    rd.add_argument("--end", help="yyyy-MM-dd")
    rd.add_argument("--json", action="store_true", help="parse the text output into JSON rows")
    rd.set_defaults(fn=cmd_read)

    ct = sub.add_parser("contact", help="queryContactName (yellow page / risk)")
    ct.add_argument("--phone", required=True)
    ct.set_defaults(fn=cmd_contact)

    sd = sub.add_parser("send", help="sendSms (real SMS; needs --yes)")
    sd.add_argument("--phone", required=True)
    sd.add_argument("--message", required=True)
    sd.add_argument("--sim-slot", type=int, choices=[1, 2], default=None)
    sd.add_argument("--yes", action="store_true")
    sd.set_defaults(fn=cmd_send)

    mr = sub.add_parser("mark-read", help="markAllAsRead (needs --yes)")
    mr.add_argument("--yes", action="store_true")
    mr.set_defaults(fn=cmd_mark_read)

    st = sub.add_parser("setting", help="toggleSetting (needs --yes)")
    st.add_argument("--key", required=True, choices=["smart_sms", "collapse_verification",
                                                     "hide_verification_lockscreen", "open_trash_bin"])
    st.add_argument("--value", choices=["true", "false"])
    st.add_argument("--yes", action="store_true")
    st.set_defaults(fn=cmd_setting)

    args = p.parse_args()
    args.fn(args)


if __name__ == "__main__":
    main()
