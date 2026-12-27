#!/usr/bin/env python3
"""本机邮箱 AppFunction CLI (com.android.email)。自动处理 adb 连接。"""
import argparse, html, json, os, re, shlex, subprocess, sys, time

PKG = "com.android.email"
F = "com.kingsoft.email.appfunction.functions.EmailFunctions"
PRIV = "/storage/emulated/0/Android/data/com.android.email/files"
_READY = False


def adb(*args, timeout=40):
    return subprocess.run(["adb", *args], capture_output=True, text=True, timeout=timeout)


def device_ready():
    global _READY
    if _READY:
        return True
    out = adb("devices", timeout=20).stdout
    if re.search(r"^\S+\s+device$", out, re.M):
        _READY = True
        return True
    subprocess.run(["adb-auto"], capture_output=True, timeout=30)
    out = adb("devices", timeout=20).stdout
    _READY = bool(re.search(r"^\S+\s+device$", out, re.M))
    return _READY


def execute(fn, params, timeout=70, retries=1):
    """Call AppFunction. --parameters value is itself a JSON string (double-encoded)."""
    if not device_ready():
        raise RuntimeError("adb device unavailable; check adb-auto")
    payload = json.dumps(json.dumps(params, ensure_ascii=False))
    cmd = (f'cmd app_function execute-app-function --package {PKG} '
           f'--function "{F}#{fn}" --parameters {payload}')
    last = ""
    for attempt in range(retries + 1):
        try:
            p = subprocess.run(["adb", "shell", cmd], capture_output=True, text=True, timeout=timeout)
        except subprocess.TimeoutExpired:
            last = "TIMEOUT"
            continue
        text = (p.stdout or "") + (p.stderr or "")
        try:
            rv = json.loads(text).get("androidAppfunctionsReturnValue")
        except json.JSONDecodeError:
            last = text.strip()[:300]
            continue
        if rv:
            return rv[0]
        last = text.strip()[:300]
    return {"success": [False], "message": [last]}


def data_of(rv):
    if not rv.get("success", [False])[0]:
        raise RuntimeError(str(rv.get("message", ["failed"])[0]))
    raw = rv.get("data", [""])[0]
    try:
        return json.loads(raw)
    except (json.JSONDecodeError, TypeError):
        return {"raw": raw}


def acct(args):
    if getattr(args, "account", None):
        return args.account
    d = data_of(execute("emailGetAccounts", {}))
    accs = d.get("accounts", [])
    if not accs:
        raise RuntimeError("没有已登录邮箱账号")
    return accs[0]["id"]


def clean(s):
    if not s:
        return ""
    s = re.sub(r"<(script|style)[^>]*>.*?</\1>", "", s, flags=re.S | re.I)
    s = re.sub(r"<br\s*/?>", "\n", s, flags=re.I)
    s = re.sub(r"</(p|div|tr|h\d|li)>", "\n", s, flags=re.I)
    s = re.sub(r"<[^>]+>", "", s)
    s = html.unescape(s)
    s = re.sub(r"[ \t]+", " ", s)
    return re.sub(r"\n\s*\n+", "\n", s).strip()


def stage(path):
    """把附件放进邮箱 app 私有目录（app 只能读这里，别处会静默丢附件）。"""
    base = os.path.basename(path).replace(" ", "_")
    dst = PRIV + "/" + base
    adb("shell", "mkdir", "-p", PRIV)
    r = adb("shell", "cp", "-f", shlex.quote(path), shlex.quote(dst))
    if r.returncode != 0 or "No such file" in (r.stderr or ""):
        r = adb("push", path, dst, timeout=120)
        if r.returncode != 0:
            raise RuntimeError("附件无法放入私有目录: " + (r.stderr or "")[:200])
    return dst


def require_yes(args):
    if not args.yes:
        raise RuntimeError("这是写操作，确认后加 --yes 执行")


# ---------- 读 ----------
def cmd_accounts(args):
    d = data_of(execute("emailGetAccounts", {}))
    for a in d.get("accounts", []):
        print(f"id={a['id']}  {a.get('email', '')}")


def cmd_folders(args):
    p = {"syncFirst": False}
    if args.account:
        p["accountId"] = args.account
    d = data_of(execute("emailGetFolders", p, timeout=70, retries=1))
    for ac in d.get("accounts", []):
        print(f"[{ac.get('email')}]")
        for f in ac.get("default_folders", []) + ac.get("folders", []):
            print(f"  {f.get('type') or f.get('name_raw'):<10} id={f.get('folder_id') or f.get('id')}  {f.get('name')}  ({f.get('totalCount')})")


def cmd_list(args):
    p = {"folderType": args.folder, "syncFirst": False, "limit": args.max, "includeBody": False}
    if args.account:
        p["accountId"] = args.account
    if args.keyword:
        p["keyword"] = args.keyword
    if args.sender:
        p["sender"] = args.sender
    if args.recipient:
        p["recipient"] = args.recipient
    if args.unread:
        p["unreadOnly"] = True
    if args.starred:
        p["starredOnly"] = True
    if args.start:
        p["startTime"] = args.start
    if args.end:
        p["endTime"] = args.end
    d = data_of(execute("emailGetMails", p))
    for m in d.get("mails", []):
        flags = ("*" if m.get("isStarred") else " ") + ("U" if not m.get("isRead") else " ") + ("@" if m.get("hasAttachments") else " ")
        print(f"{m['id']:>6} [{flags}] {m.get('date', '')[:16]:<16} {str(m.get('sender', ''))[:24]:<24} {str(m.get('subject', ''))[:46]}")
    print(f"-- {d.get('count', 0)}/{d.get('totalMatched', 0)} --")


def cmd_search(args):
    args.folder = "all"
    args.max = args.max
    cmd_list(args)


def cmd_get(args):
    p = {"accountId": acct(args), "mailId": args.id, "includeBody": not args.no_body,
         "includeAttachments": True, "syncBodyFirst": False}
    d = data_of(execute("emailGetMailDetail", p, timeout=80, retries=2))
    print(f"主题: {d.get('subject', '')}")
    print(f"发件: {d.get('from', '')}")
    print(f"收件: {d.get('to', '')}")
    if d.get("cc"):
        print(f"抄送: {d['cc']}")
    print(f"时间: {d.get('date', '')}  文件夹: {d.get('folder', '')}")
    print(f"星标: {'是' if d.get('isStarred') else '否'}  已读: {'是' if d.get('isRead') else '否'}")
    atts = d.get("attachments", [])
    if atts:
        print("附件: " + ", ".join(f"{a.get('name')}({a.get('size')})" for a in atts))
    if not args.no_body:
        print("\n" + clean(d.get("body", "")))


def cmd_contacts(args):
    p = {"limit": args.max}
    if args.account:
        p["accountId"] = args.account
    if args.keyword:
        p["keyword"] = args.keyword
    d = data_of(execute("emailGetContacts", p))
    for ac in d.get("accounts", []):
        print(f"[{ac.get('email')}] {ac.get('count')}/{ac.get('totalCount')}")
        for c in ac.get("contacts", []):
            print(f"  {c.get('name', ''):<20} {c.get('email', '')}")


def cmd_attachinfo(args):
    d = data_of(execute("emailGetAttachmentInfo", {"accountId": acct(args), "mailId": args.id}))
    for a in d.get("attachments", []):
        print(f"id={a.get('id')} {a.get('name')} size={a.get('size')} state={a.get('downloadState')} path={a.get('localUri', '')}")


def cmd_download(args):
    p = {"accountId": acct(args), "mailId": args.id}
    if args.attachment_id:
        p["attachmentId"] = args.attachment_id
    d = data_of(execute("emailDownloadAttachment", p, timeout=120))
    print(json.dumps(d, ensure_ascii=False)[:500])


def cmd_sync(args):
    p = {"accountId": acct(args), "folderType": args.folder}
    d = data_of(execute("emailSyncMails", p))
    print(json.dumps(d, ensure_ascii=False)[:300])


# ---------- 写 ----------
def cmd_send(args):
    require_yes(args)
    p = {"accountId": acct(args), "to": args.to, "subject": args.subject,
         "body": args.body, "cc": args.cc or "", "bcc": args.bcc or "",
         "isHtml": args.html}
    if args.attachment:
        p["attachment"] = ",".join(stage(x) for x in args.attachment)
    d = data_of(execute("emailSendMail", p, timeout=120))
    print(json.dumps(d, ensure_ascii=False)[:500])


def cmd_reply(args):
    require_yes(args)
    p = {"accountId": acct(args), "mailId": args.id, "body": args.body,
         "replyAll": args.all, "isHtml": args.html}
    d = data_of(execute("emailReplyMail", p, timeout=120))
    print(json.dumps(d, ensure_ascii=False)[:500])


def cmd_forward(args):
    require_yes(args)
    p = {"accountId": acct(args), "mailId": args.id, "to": args.to,
         "body": args.body or "", "cc": args.cc or ""}
    d = data_of(execute("emailForwardMail", p, timeout=120))
    print(json.dumps(d, ensure_ascii=False)[:500])


def cmd_draft(args):
    require_yes(args)
    p = {"accountId": acct(args), "to": args.to or "", "subject": args.subject or "",
         "body": args.body or "", "cc": args.cc or "", "bcc": args.bcc or "",
         "isHtml": args.html}
    if args.attachment:
        p["attachment"] = ",".join(stage(x) for x in args.attachment)
    d = data_of(execute("emailSaveDraft", p, timeout=120))
    print(json.dumps(d, ensure_ascii=False)[:500])


def cmd_read(args):
    require_yes(args)
    d = data_of(execute("emailMarkRead", {"accountId": acct(args), "mailIds": ",".join(map(str, args.ids)),
                                          "isRead": not args.unread, "limit": 50}))
    print(json.dumps(d, ensure_ascii=False)[:300])


def cmd_star(args):
    require_yes(args)
    d = data_of(execute("emailMarkStarred", {"accountId": acct(args), "mailIds": ",".join(map(str, args.ids)),
                                             "starred": not args.nostar, "limit": 50}))
    print(json.dumps(d, ensure_ascii=False)[:300])


def cmd_move(args):
    require_yes(args)
    d = data_of(execute("emailMoveMail", {"accountId": acct(args), "mailIds": ",".join(map(str, args.ids)),
                                          "targetFolder": args.to, "sourceFolder": args.from_folder or "", "limit": 50}))
    print(json.dumps(d, ensure_ascii=False)[:300])


def cmd_openapp(args):
    d = data_of(execute("emailOpenApp", {}, timeout=30))
    print(json.dumps(d, ensure_ascii=False)[:200])


def cmd_open(args):
    d = data_of(execute("emailOpenMail", {"accountId": acct(args), "mailId": args.id}, timeout=30))
    print(json.dumps(d, ensure_ascii=False)[:200])


def build():
    ap = argparse.ArgumentParser(description="本机邮箱 CLI")
    sub = ap.add_subparsers(dest="cmd", required=True)

    def acc(p):
        p.add_argument("--account", type=int, help="账号id，默认第一个已登录账号")

    sub.add_parser("accounts", help="列出邮箱账号").set_defaults(func=cmd_accounts)
    p = sub.add_parser("folders", help="文件夹列表"); acc(p); p.set_defaults(func=cmd_folders)

    p = sub.add_parser("list", help="邮件列表")
    acc(p)
    p.add_argument("--folder", default="inbox", help="inbox/sent/draft/trash/starred/spam/all")
    p.add_argument("--max", type=int, default=20)
    p.add_argument("--keyword"); p.add_argument("--from", dest="sender")
    p.add_argument("--to", dest="recipient")
    p.add_argument("--unread", action="store_true"); p.add_argument("--starred", action="store_true")
    p.add_argument("--start", help="yyyy-MM-dd"); p.add_argument("--end", help="yyyy-MM-dd")
    p.set_defaults(func=cmd_list)

    p = sub.add_parser("search", help="搜索(本地快速)")
    acc(p); p.add_argument("keyword"); p.add_argument("--max", type=int, default=20)
    p.set_defaults(func=cmd_search)

    p = sub.add_parser("get", help="邮件全文+附件")
    acc(p); p.add_argument("id", type=int); p.add_argument("--no-body", action="store_true")
    p.set_defaults(func=cmd_get)

    p = sub.add_parser("contacts", help="联系人"); acc(p)
    p.add_argument("--keyword"); p.add_argument("--max", type=int, default=100)
    p.set_defaults(func=cmd_contacts)

    p = sub.add_parser("attachinfo", help="附件信息"); acc(p); p.add_argument("id", type=int)
    p.set_defaults(func=cmd_attachinfo)
    p = sub.add_parser("download", help="下载附件"); acc(p)
    p.add_argument("id", type=int); p.add_argument("--attachment-id", type=int)
    p.set_defaults(func=cmd_download)
    p = sub.add_parser("sync", help="同步新邮件"); acc(p)
    p.add_argument("--folder", default="inbox", help="inbox/sent/all")
    p.set_defaults(func=cmd_sync)

    p = sub.add_parser("send", help="发新邮件(写,需--yes)")
    p.add_argument("--to", required=True); p.add_argument("--subject", required=True)
    p.add_argument("--body", required=True); p.add_argument("--cc"); p.add_argument("--bcc")
    p.add_argument("--html", action="store_true")
    p.add_argument("--attachment", nargs="*", help="附件路径，自动放入app私有目录")
    p.add_argument("--yes", action="store_true"); p.set_defaults(func=cmd_send)

    p = sub.add_parser("reply", help="回复(写,需--yes)"); acc(p)
    p.add_argument("id", type=int); p.add_argument("--body", required=True)
    p.add_argument("--all", action="store_true"); p.add_argument("--html", action="store_true")
    p.add_argument("--yes", action="store_true"); p.set_defaults(func=cmd_reply)

    p = sub.add_parser("forward", help="转发(写,需--yes)"); acc(p)
    p.add_argument("id", type=int); p.add_argument("--to", required=True)
    p.add_argument("--body"); p.add_argument("--cc")
    p.add_argument("--yes", action="store_true"); p.set_defaults(func=cmd_forward)

    p = sub.add_parser("draft", help="存草稿(写,需--yes)")
    p.add_argument("--to"); p.add_argument("--subject"); p.add_argument("--body")
    p.add_argument("--cc"); p.add_argument("--bcc"); p.add_argument("--html", action="store_true")
    p.add_argument("--attachment", nargs="*")
    p.add_argument("--yes", action="store_true"); p.set_defaults(func=cmd_draft)

    p = sub.add_parser("read", help="标已读(写,需--yes)"); acc(p)
    p.add_argument("ids", nargs="+", type=int); p.add_argument("--unread", action="store_true")
    p.add_argument("--yes", action="store_true"); p.set_defaults(func=cmd_read)

    p = sub.add_parser("star", help="加星标(写,需--yes)"); acc(p)
    p.add_argument("ids", nargs="+", type=int); p.add_argument("--nostar", action="store_true")
    p.add_argument("--yes", action="store_true"); p.set_defaults(func=cmd_star)

    p = sub.add_parser("move", help="移动文件夹(写,需--yes)"); acc(p)
    p.add_argument("ids", nargs="+", type=int); p.add_argument("--to", required=True)
    p.add_argument("--from", dest="from_folder")
    p.add_argument("--yes", action="store_true"); p.set_defaults(func=cmd_move)

    sub.add_parser("openapp", help="打开邮箱App").set_defaults(func=cmd_openapp)
    p = sub.add_parser("open", help="打开指定邮件"); acc(p)
    p.add_argument("id", type=int); p.set_defaults(func=cmd_open)
    return ap


if __name__ == "__main__":
    args = build().parse_args()
    try:
        args.func(args)
    except Exception as e:
        print("ERR: " + str(e), file=sys.stderr)
        sys.exit(1)
