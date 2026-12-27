---
name: android-contacts
description: '本机 Android 联系人/通话记录（com.android.contacts）：搜索联系人、查通话记录、号码归属地、新建/修改联系人、去重合并。走联系人 App 的 AppFunctions（cmd app_function），脚本自动处理 adb。'
whenToUse: '查联系人（按姓名/拼音/号码/邮箱/公司）、看通话记录、查号码归属地、加/改联系人、合并重复联系人时。'
---

# 联系人 / 通话记录（android-contacts）

**走联系人 App（`com.android.contacts`）自己的 AppFunctions**：`cmd app_function execute-app-function --package com.android.contacts`。
脚本内置 adb 自动重连（`adb-auto`）。

## 常用命令

```bash
CT="python3 $HOME/.dsh/skills/android-contacts/scripts/contacts.py"

$CT search 张                      # searchContacts：姓名/拼音/拼音首字母/号码/邮箱/公司/职位
$CT calllog --limit 20            # callLogList
$CT calllog --type missed --start 2026-12-01 --end 2026-12-31
$CT calllog --query 张老师
$CT location --phone 10086        # searchPhoneLocation 号码归属地（离线）
$CT manage --action create --name 张三 --phone 13800000000 --yes
$CT manage --action update --contact-id 15 --phone 13900000000 --yes
$CT dedupe --yes                  # contactsAutoMergeDuplicate 合并重复联系人（危险，需确认）
```

## 参数与返回

- `search`：返回 `{status, count, contacts:[{contactId,name,phones,emails,nickname,title,company}]}`；
  `count>1` 时 contacts 是数组、`count=1` 时脚本统一成数组。
- `calllog`：`{status, count, entries:[{id,number,name,type,durationSec,date}]}`；`type`=`incoming`/`outgoing`/`missed`；`--limit` 1-200 默认 20；日期支持 `YYYY-MM-DD` 或 `YYYY-MM-DD HH:mm`。
- `location`：`{status, operator, location}`，`status` 可为 `found`/`not_found`；离线库未必收录（10086 实测 not_found）。
- `manage`：`--action create` 时 `--name` 必填；`update` 时 `--contact-id` 必填。支持 `--phone/--old-phone/--delete-phone/--email/--old-email/--delete-email/--company/--title/--nickname`。
- `dedupe` 需 `--yes`；有疑似项时 App 会返回 `hasPending`，再用 `contactsOpenMergePage` 打开手动合并页（本 skill 未封装）。

## 硬约束

1. **写操作（manage / dedupe）必须用户明确要求并加 `--yes`**。未经要求不要动联系人。
2. 去重 `dedupe` 会删掉重复联系人 —— 要用户确认后再跑。
3. 读操作（search / calllog / location）随时可跑。
4. 参数类型：`limit` 传整数；其余字符串。
5. 返回是 `{"androidAppfunctionsReturnValue":[...]}`，单元素数组会被 unwrap；用脚本打印即可。

## 参考

`references/appfunctions.md`：6 个函数的完整参数表与实测返回样例。
