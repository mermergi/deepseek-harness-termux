#!/data/data/com.termux/files/usr/bin/python3
"""Android calendar helper for this Termux device.

The Xiaomi Calendar app's own AppFunctions
(`cmd app_function execute-app-function --package com.android.calendar`).
They run as the calendar app itself, so they also cover 生日 / 纪念日 / 倒数日
and 倒计时提醒.

All function ids and parameter shapes were verified live on this device
(2026-12-24). AppFunction parameters are strings (even booleans/numbers).
"""

import argparse
import json
import re
import subprocess
import sys

PKG = "com.android.calendar"
FN = "com.miui.calendar.ai.tool.functions.CalendarToolFunctions#"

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


def app_function(name, params, timeout=40):
    """Call one calendar AppFunction; return its unwrapped return value."""
    if not device_ready():
        die("adb device unavailable; run adb-auto manually")
    shell_cmd = ("cmd app_function execute-app-function --package " + PKG
                 + " --function " + json.dumps(FN + name)
                 + " --parameters " + json.dumps(json.dumps(params, ensure_ascii=False), ensure_ascii=False))
    proc = subprocess.run(["adb", "shell", shell_cmd], capture_output=True, text=True, timeout=timeout)
    text = (proc.stdout or "") + (proc.stderr or "")
    if "Error executing app function" in text or "AppFunctionException" in text:
        die(text.strip()[:500])
    try:
        data = json.loads(text)
    except json.JSONDecodeError:
        die("unexpected output: " + text.strip()[:400])
    return _unwrap(data.get("androidAppfunctionsReturnValue"))


def parse_events_result(v):
    """queryEvents/createEvent return: {events: json-string or list, total: n}."""
    if not isinstance(v, dict):
        return v
    ev = v.get("events")
    if isinstance(ev, str):
        try:
            inner = json.loads(ev)
            return inner
        except json.JSONDecodeError:
            return {"events": ev, "total": v.get("total")}
    return {"events": ev or [], "total": v.get("total")}


def print_events(v):
    d = parse_events_result(v)
    events = d.get("events") if isinstance(d, dict) else d
    if isinstance(events, str):
        print(events)
        return
    if not events:
        print("(no events)")
        return
    print(f"total={d.get('total', len(events))}")
    for e in events:
        mark = "ALLDAY" if e.get("is_all_day") else "     "
        print(f"[{e.get('event_id')}] {mark} {e.get('start_time')} ~ {e.get('end_time', '')} {e.get('title')}")
        for k in ("location", "description", "rrule", "event_type"):
            if e.get(k) not in (None, ""):
                print(f"        {k}: {e[k]}")


def print_op(v):
    if isinstance(v, dict) and "success" in v:
        msg = v.get("message")
        print(f"success={v.get('success')} {msg if msg else ''}")
    else:
        print(v)


# ---------------- AppFunction subcommands ----------------

def cmd_query(args):
    params = {"startTime": args.start, "endTime": args.end, "maxResults": str(args.max)}
    if args.keyword:
        params["keyword"] = args.keyword
    print_events(app_function("queryEvents", params))


def cmd_add(args):
    params = {
        "title": args.title,
        "startTime": args.start,
        "endTime": args.end,
        "isAllDay": "true" if args.all_day else "false",
        "location": args.location or "",
        "description": args.description or "",
        "rrule": args.rrule or "",
        "reminder": args.reminder or "",
        "needAlarm": "true" if args.need_alarm else "false",
        "needCountdown": "true" if args.need_countdown else "false",
    }
    print_op(app_function("createEvent", params))


def cmd_update(args):
    params = {"eventId": str(args.id)}
    if args.title is not None: params["title"] = args.title
    if args.start is not None: params["startTime"] = args.start
    if args.end is not None: params["endTime"] = args.end
    if args.all_day is not None: params["isAllDay"] = "true" if args.all_day else "false"
    if args.location is not None: params["location"] = args.location
    if args.description is not None: params["description"] = args.description
    if args.rrule is not None: params["rrule"] = args.rrule
    if args.reminder is not None: params["reminder"] = args.reminder
    if args.need_alarm is not None: params["needAlarm"] = "true" if args.need_alarm == "true" else "false"
    if args.need_countdown is not None: params["needCountdown"] = "true" if args.need_countdown == "true" else "false"
    print_op(app_function("updateEvent", params))


def cmd_delete(args):
    if not args.yes:
        die("delete requires --yes")
    print_op(app_function("deleteEvent", {"eventId": str(args.id)}))


def cmd_birthday(args):
    params = {
        "name": args.name, "date": args.date, "dateType": args.date_type or "solar",
        "useYear": "true" if args.use_year else "false",
        "reminder": args.reminder or "", "needAlarm": "true" if args.need_alarm else "false",
    }
    print_op(app_function("createBirthday", params))


def cmd_countdown(args):
    params = {
        "content": args.content, "date": args.date, "repeatType": args.repeat_type or "once",
        "remindBefore3Day": "true" if args.remind_before_3day else "false",
        "reminderTime": args.reminder_time or "10:00", "needAlarm": "true" if args.need_alarm else "false",
    }
    print_op(app_function("createCountdown", params))


def cmd_anniversary(args):
    params = {
        "content": args.content, "date": args.date, "dateType": args.date_type or "solar",
        "remindBefore3Day": "true" if args.remind_before_3day else "false",
        "reminderTime": args.reminder_time or "10:00", "needAlarm": "true" if args.need_alarm else "false",
    }
    print_op(app_function("createAnniversary", params))


def cmd_festivals(args):
    params = {}
    if args.year is not None: params["year"] = str(args.year)
    if args.month is not None: params["month"] = str(args.month)
    if args.name: params["name"] = args.name
    print(json.dumps(app_function("queryFestivals", params), ensure_ascii=False)[:4000])


def cmd_holidays(args):
    params = {}
    if args.year is not None: params["year"] = str(args.year)
    if args.month is not None: params["month"] = str(args.month)
    if args.name: params["name"] = args.name
    print(json.dumps(app_function("queryLegalHolidays", params), ensure_ascii=False)[:4000])


def cmd_cleanup(args):
    """Delete by title prefix (test cleanup only); goes through AppFunction delete."""
    if not args.yes:
        die("cleanup requires --yes")
    d = parse_events_result(app_function("queryEvents", {
        "startTime": "2000-01-01T00:00:00+08:00", "endTime": "2100-01-01T00:00:00+08:00",
        "keyword": args.prefix, "maxResults": "100"}))
    for e in d.get("events", []):
        if e.get("title", "").startswith(args.prefix):
            print(e.get("event_id"), e.get("title"), "->",
                  app_function("deleteEvent", {"eventId": str(e.get("event_id"))}))


def main():
    p = argparse.ArgumentParser(description=__doc__)
    sub = p.add_subparsers(dest="cmd", required=True)

    q = sub.add_parser("query", help="queryEvents within a time range")
    q.add_argument("--start", required=True, help="ISO 8601, e.g. 2026-01-01T00:00:00+08:00")
    q.add_argument("--end", required=True)
    q.add_argument("--keyword")
    q.add_argument("--max", type=int, default=20)
    q.set_defaults(fn=cmd_query)

    a = sub.add_parser("add", help="createEvent")
    a.add_argument("--title", required=True)
    a.add_argument("--start", required=True, help="ISO 8601")
    a.add_argument("--end", required=True, help="ISO 8601")
    a.add_argument("--all-day", action="store_true")
    a.add_argument("--location", default="")
    a.add_argument("--description", default="")
    a.add_argument("--rrule", default="", help="RFC 5545, e.g. FREQ=WEEKLY;COUNT=2")
    a.add_argument("--reminder", default="", help="comma separated minutes, e.g. 15,60")
    a.add_argument("--need-alarm", action="store_true")
    a.add_argument("--need-countdown", action="store_true")
    a.set_defaults(fn=cmd_add)

    u = sub.add_parser("update", help="updateEvent (only fields given are sent)")
    u.add_argument("--id", type=int, required=True)
    u.add_argument("--title"); u.add_argument("--start"); u.add_argument("--end")
    u.add_argument("--all-day", type=lambda x: x.lower() == "true")
    u.add_argument("--location"); u.add_argument("--description"); u.add_argument("--rrule")
    u.add_argument("--reminder"); u.add_argument("--need-alarm", choices=["true", "false"])
    u.add_argument("--need-countdown", choices=["true", "false"])
    u.set_defaults(fn=cmd_update)

    d = sub.add_parser("delete", help="deleteEvent by id")
    d.add_argument("--id", type=int, required=True)
    d.add_argument("--yes", action="store_true")
    d.set_defaults(fn=cmd_delete)

    b = sub.add_parser("birthday", help="createBirthday")
    b.add_argument("--name", required=True); b.add_argument("--date", required=True)
    b.add_argument("--date-type", choices=["solar", "lunar"]); b.add_argument("--no-use-year", dest="use_year", action="store_false", default=True)
    b.add_argument("--reminder", default=""); b.add_argument("--need-alarm", action="store_true")
    b.set_defaults(fn=cmd_birthday)

    c = sub.add_parser("countdown", help="createCountdown")
    c.add_argument("--content", required=True); c.add_argument("--date", required=True)
    c.add_argument("--repeat-type", choices=["once", "monthly", "yearly"])
    c.add_argument("--remind-before-3day", action="store_true")
    c.add_argument("--reminder-time"); c.add_argument("--need-alarm", action="store_true")
    c.set_defaults(fn=cmd_countdown)

    an = sub.add_parser("anniversary", help="createAnniversary")
    an.add_argument("--content", required=True); an.add_argument("--date", required=True)
    an.add_argument("--date-type", choices=["solar", "lunar"])
    an.add_argument("--remind-before-3day", action="store_true")
    an.add_argument("--reminder-time"); an.add_argument("--need-alarm", action="store_true")
    an.set_defaults(fn=cmd_anniversary)

    f = sub.add_parser("festivals", help="queryFestivals")
    f.add_argument("--year", type=int); f.add_argument("--month", type=int); f.add_argument("--name")
    f.set_defaults(fn=cmd_festivals)

    h = sub.add_parser("holidays", help="queryLegalHolidays")
    h.add_argument("--year", type=int); h.add_argument("--month", type=int); h.add_argument("--name")
    h.set_defaults(fn=cmd_holidays)

    cl = sub.add_parser("cleanup", help="delete events whose title starts with --prefix")
    cl.add_argument("--prefix", required=True); cl.add_argument("--yes", action="store_true")
    cl.set_defaults(fn=cmd_cleanup)

    args = p.parse_args()
    args.fn(args)


if __name__ == "__main__":
    main()
