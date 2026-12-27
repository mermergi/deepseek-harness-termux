#!/data/data/com.termux/files/usr/bin/python3
"""Xiaomi Notes helper for this Termux device.

Reads/writes notes through the system AppFunctions service (`cmd app_function`),
which runs as the notes app itself and therefore bypasses the signature-locked
AgenticNoteProvider / content://notes providers that reject adb shell.

All functions used here were verified live on this device (2026-12-13).
"""

import argparse
import json
import re
import subprocess
import sys

PKG = "com.miui.notes"
FN = "com.miui.notes.action.appFunction.NoteAppFunction"
FIND = FN + "#findNotes"
GET = FN + "#getNotes"
SHOW = FN + "#showNote"
CREATE = FN + "#createNote"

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


def execute(function_id, params, timeout=40):
    """Call an AppFunction; return the unwrapped return value."""
    if not device_ready():
        raise RuntimeError("adb device unavailable; run adb-auto manually")
    shell_cmd = "cmd app_function execute-app-function --package " + PKG \
        + " --function " + json.dumps(function_id) \
        + " --parameters " + json.dumps(json.dumps(params, ensure_ascii=False))
    proc = subprocess.run(["adb", "shell", shell_cmd], capture_output=True, text=True, timeout=timeout)
    text = (proc.stdout or "") + (proc.stderr or "")
    if "Error executing app function" in text or "AppFunctionException" in text:
        raise RuntimeError(text.strip()[:400])
    try:
        data = json.loads(text)
    except json.JSONDecodeError:
        raise RuntimeError("unexpected output: " + text.strip()[:300])
    return data.get("androidAppfunctionsReturnValue")


def unwrap(v):
    """AppFunction response fields are arrays; collapse single-element ones."""
    if isinstance(v, list):
        if len(v) == 1:
            return unwrap(v[0])
        return [unwrap(x) for x in v]
    if isinstance(v, dict):
        return {k: unwrap(x) for k, x in v.items()}
    return v


def clean(s):
    """Strip the invisible word-joiner \u2062 the notes app uses as a spacer."""
    if not isinstance(s, str):
        return ""
    s = s.replace("\u2062", "")
    s = re.sub(r"\n{3,}", "\n\n", s)
    return s.strip()


def die(msg):
    print("ERROR: " + msg, file=sys.stderr)
    sys.exit(1)


def note_lines(notes):
    if not notes:
        print("(no notes)")
        return
    rows = [unwrap(n) for n in notes]
    for n in rows:
        nid = n.get("id", "?")
        title = clean(n.get("title")) or "(无标题)"
        content = clean(n.get("content"))
        folder = n.get("folderId", "0")
        print(f"# {nid}  [{title}]  folder={folder}")
        print(content)
        print()


def cmd_list(args):
    params = {"findNotesParams": {"query": "", "maxCount": args.max}}
    notes = execute(FIND, params)
    note_lines(notes)


def cmd_search(args):
    params = {"findNotesParams": {"query": args.query, "maxCount": args.max}}
    notes = execute(FIND, params)
    note_lines(notes)


def cmd_get(args):
    ids = args.ids
    if not ids:
        die("get requires at least one note id")
    result = execute(GET, {"noteIds": ids})
    note_lines(result if isinstance(result, list) else [result])


def cmd_show(args):
    result = execute(SHOW, {"noteId": args.id})
    print(json.dumps(unwrap(result), ensure_ascii=False))
    print("(showNote returns a PendingIntent that opens the note in the app)")


def cmd_create(args):
    if not args.title and not args.content:
        die("create requires --title and/or --content")
    if not args.yes:
        die("create is a write operation; pass --yes after confirming with the user")
    params_obj = {"title": args.title, "content": args.content}
    if args.folder_id is not None:
        params_obj["folderId"] = args.folder_id
    result = execute(CREATE, {"createNoteParams": params_obj})
    note_lines(result if isinstance(result, list) else [result])


def main():
    ap = argparse.ArgumentParser(description="Read/write Xiaomi Notes via AppFunctions")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("list", help="list recent notes")
    p.add_argument("--max", type=int, default=20, help="max note count (default 20)")
    p.set_defaults(func=cmd_list)

    p = sub.add_parser("search", help="search notes by keyword")
    p.add_argument("query")
    p.add_argument("--max", type=int, default=20)
    p.set_defaults(func=cmd_search)

    p = sub.add_parser("get", help="get notes by id")
    p.add_argument("ids", nargs="+")
    p.set_defaults(func=cmd_get)

    p = sub.add_parser("show", help="open a note in the app (PendingIntent)")
    p.add_argument("id")
    p.set_defaults(func=cmd_show)

    p = sub.add_parser("create", help="create a note (write, requires --yes)")
    p.add_argument("--title", default="")
    p.add_argument("--content", default="")
    p.add_argument("--folder-id", default=None)
    p.add_argument("--yes", action="store_true", help="confirm write operation")
    p.set_defaults(func=cmd_create)

    args = ap.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
