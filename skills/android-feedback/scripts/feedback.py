#!/data/data/com.termux/files/usr/bin/python3
"""Xiaomi feedback (服务与反馈) helper for this Termux device, via the BugReport app AppFunctions.

Calls `cmd app_function execute-app-function --package com.miui.bugreport`.
Function namespace: com.miui.bugreport.osbot.BugReportToolFunctions#<name>

submit_feedback workflow (enforced by the app itself):
  1. get_domains(problemClass) -> pick a domain
  2. get_tags(problemClass, domain) -> pick a tagId
  3. ask the user about images / log upload / contact, then submit_feedback(...)

Verified live on this device 2026-12-24.
"""

import argparse
import json
import re
import subprocess
import sys
import time

PKG = "com.miui.bugreport"
FN = "com.miui.bugreport.osbot.BugReportToolFunctions#"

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


def parse_payload(v):
    """Response shape: {success: bool, payload: json-string, message: str}."""
    if isinstance(v, dict) and isinstance(v.get("payload"), str):
        try:
            return json.loads(v["payload"])
        except json.JSONDecodeError:
            return {"payload_raw": v["payload"], "message": v.get("message")}
    return v


def show(v):
    print(json.dumps(parse_payload(v), ensure_ascii=False, indent=1))


def cmd_domains(args):
    show(app_function("get_domains", {"problemClass": args.problem_class}))


def cmd_tags(args):
    show(app_function("get_tags", {"problemClass": args.problem_class, "domain": args.domain}))


def cmd_feedbacks(args):
    show(app_function("get_feedback_list", {"limit": args.limit}))


def cmd_reply(args):
    params = {"feedbackId": int(args.feedback_id)}
    if args.message is not None:
        params["message"] = args.message
    if args.attachments:
        params["attachmentPaths"] = args.attachments
    if args.message is None and not args.attachments:
        die("add_reply needs --message and/or --attachments")
    if not args.yes:
        die("add_reply posts a reply to feedback; confirm with the user then pass --yes")
    print(json.dumps(app_function("add_reply", params), ensure_ascii=False))


def cmd_open(args):
    print(json.dumps(app_function("open_feedback_detail", {"feedbackId": int(args.feedback_id)}),
                     ensure_ascii=False))


def cmd_submit(args):
    # The app requires: explicit user consent, explicit log-upload answer,
    # domain+tag from get_domains/get_tags, optional images and contact.
    params = {
        "description": args.description,
        "problemClass": args.problem_class,
        "domain": args.domain,
        "tagId": str(args.tag_id),
        "needLog": bool(args.need_log),
        "attachmentPaths": args.attachments or "",
        "contactInfo": args.contact or "",
        "occurrenceTime": int(args.occurrence_time) if args.occurrence_time else int(time.time() * 1000),
    }
    if not args.yes:
        die("submit_feedback sends a real feedback to Xiaomi; needs user consent + --yes")
    print(json.dumps(app_function("submit_feedback", params), ensure_ascii=False))


def main():
    p = argparse.ArgumentParser(description=__doc__)
    sub = p.add_subparsers(dest="cmd", required=True)

    d = sub.add_parser("domains", help="get_domains: list feedback domains")
    d.add_argument("--problem-class", type=int, default=1, choices=[1, 2],
                   help="1=Bug/问题反馈, 2=建议反馈")
    d.set_defaults(fn=cmd_domains)

    t = sub.add_parser("tags", help="get_tags: tags for a domain")
    t.add_argument("--problem-class", type=int, default=1, choices=[1, 2])
    t.add_argument("--domain", required=True)
    t.set_defaults(fn=cmd_tags)

    f = sub.add_parser("list", help="get_feedback_list: your submitted feedback")
    f.add_argument("--limit", type=int, default=10)
    f.set_defaults(fn=cmd_feedbacks)

    s = sub.add_parser("submit", help="submit_feedback (needs user consent + --yes)")
    s.add_argument("--description", required=True)
    s.add_argument("--problem-class", type=int, default=1, choices=[1, 2])
    s.add_argument("--domain", required=True)
    s.add_argument("--tag-id", required=True)
    s.add_argument("--need-log", action="store_true", help="user explicitly agreed to upload logs")
    s.add_argument("--attachments", help="comma separated content:// URIs, max 3")
    s.add_argument("--contact")
    s.add_argument("--occurrence-time", type=int, help="epoch ms")
    s.add_argument("--yes", action="store_true")
    s.set_defaults(fn=cmd_submit)

    r = sub.add_parser("reply", help="add_reply to an existing feedback (needs --yes)")
    r.add_argument("--feedback-id", required=True)
    r.add_argument("--message")
    r.add_argument("--attachments")
    r.add_argument("--yes", action="store_true")
    r.set_defaults(fn=cmd_reply)

    o = sub.add_parser("open", help="open_feedback_detail")
    o.add_argument("--feedback-id", required=True)
    o.set_defaults(fn=cmd_open)

    args = p.parse_args()
    args.fn(args)


if __name__ == "__main__":
    main()
