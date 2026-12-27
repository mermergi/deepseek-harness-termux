---
name: email
description: 读写本机小米邮箱(com.android.email)：列账号/邮件、搜索、读全文与附件、发/回复/转发/草稿、已读星标移动、同步、下载附件。走系统 AppFunction，脚本自动处理 adb。
---

# 邮箱（本机 com.android.email）

脚本：`scripts/email.py`，直接执行，不要读进上下文：
```
S=~/.dsh/skills/email/scripts/email.py
python3 $S <命令> [参数]
```
脚本自动跑 `adb-auto`，不要手动连 adb。

## 读
```
accounts                         列账号(id + 邮箱地址)
folders [--account N]            文件夹列表
list [--folder inbox] [--max 20] [--keyword 词] [--from X] [--to X]
     [--unread] [--starred] [--start 日期] [--end 日期]
                                 邮件列表；folder: inbox/sent/draft/trash/starred/spam/all
search <词> [--max 20]           搜索(本地快速，syncFirst=false)
get <id> [--no-body]             邮件全文(HTML转纯文本)+附件信息
contacts [--keyword 词]          联系人(按账号分组)
attachinfo <id>                  附件元数据(下载状态/本地路径)
download <id> [--attachment-id N] 下载附件
sync [--folder inbox]            主动同步(收件箱/已发送)
```
输出：`[flags]` = 星标/未读/有附件。

## 写（都要显式 `--yes`，否则拒绝执行）
```
send --to 地址 --subject 主题 --body 正文 [--cc] [--bcc]
     [--attachment 图片路径 ...] [--html] --yes
reply <id> --body 正文 [--all] [--html] --yes
forward <id> --to 地址 [--body 正文] [--cc] --yes
draft [--to] [--subject] [--body] [--attachment 路径 ...] --yes   存草稿
read <id...> [--unread] --yes        标已读/未读
star <id...> [--nostar] --yes        加/取消星标
move <id...> --to 文件夹 [--from 源] --yes
```
`--account N` 可指定账号，默认第一个已登录账号。

## 关键坑（实测）
- **附件必须先放进 app 私有目录**：邮箱 app 无存储权限，读不到别处文件。`send/draft` 的 `--attachment` 脚本会自动 `adb shell cp` 到 `/storage/emulated/0/Android/data/com.android.email/files/` 再传路径。直接传相册原路径或 `content://` URI 会「登记成功但附件静默丢失」（返回 attachmentCount=1 但邮件里没附件）。
- **别信返回的 attachmentCount**：发完用 `get <id>` 看 `附件:` 行确认真实存在（loadState=ready）。
- **搜索用本地快速路径**：`syncFirst=true` 的查询常超时；刚发的邮件本地 sent 缓存要等 `sync` 后才可见。
- 包名 `com.android.email`（金山/WPS 内核），函数前缀 `com.kingsoft.email.appfunction.functions.EmailFunctions`。当前账号 `2064251052@qq.com`(id=1)。

## 手动才行
- 删除邮件：AppFunction 没有删除函数，需在 App 里手动删。
