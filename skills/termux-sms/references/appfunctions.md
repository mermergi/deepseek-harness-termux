# 短信 AppFunction 参考（com.android.mms）

`adb shell cmd app_function list-app-functions --package com.android.mms` 列出 5 个函数，
命名空间 `com.android.mms.osbot.appfunction.functions.MmsAppFunctions#<name>`。

| 函数 | 说明 |
|---|---|
| `readSms` | 读 SMS/MMS/RCS，支持 folder/类型/号码/关键词/卡槽/日期筛选 |
| `sendSms` | 发短信（长短信自动分段、可指定 simSlot） |
| `queryContactName` | 号码黄页查询：name/tag/source/isRisky/isDefraud |
| `markAllAsRead` | 一键全部已读（含 sms/mms/rms 表、会话未读、取消通知） |
| `toggleSetting` | 短信设置开关：smart_sms / collapse_verification / hide_verification_lockscreen / open_trash_bin |

## 参数类型（和前一个日历 AppFunction 不同！）

- `readSms` 的 `limit` 是 **IntType**（传数字）；`simSlot` 也是 **Int**（1 或 2）。
- 其余字符串字段直接传字符串。传错类型会报 `AppFunctionException ... should be the type of ... (code 1001)`。
- 日历那套全是字符串，这两套**不一致**——以 list-app-functions 的 `dataTypeMetadata[].type` 为准（8=string, 7=int）。

## readSms

| 参数 | 必填 | 说明 |
|---|---|---|
| `folder` | ✅ | `inbox` / `sent` / `all` |
| `messageTypes` | | 逗号分隔 `sms,mms,rcs`，默认全部 |
| `phoneNumber` | | 号码（模糊匹配） |
| `keyword` | | 正文关键词 |
| `limit` | | 每种类型最大条数，默认 10，最大 200 |
| `simSlot` | | 1 或 2 |
| `startDate` | | `yyyy-MM-dd` |
| `endDate` | | `yyyy-MM-dd` |

返回一段**文本**（不是 JSON）：

```
Found 6 message(s) in inbox:
1. (id:2586)[SIM2][SMS][2026-12-24 15:05:48] received from/to 106936892824401: 【支付宝】...
2. (id:35)[MMS][2026-03-18 14:27:43] received from/to 1065720500310618: Subject: ...
```

- 标记顺序 `[SIMn][TYPE][time]`；`[SIM1]`/`[SIM2]` 才有，MMS 无卡槽标记。
- 类型可能是 SMS / MMS / RCS。
- MMS 的 Subject 是乱码（GBK 原文被当 Latin-1 解码），可接受。
- `sms.py read --json` 会把它解析成 {id, simSlot, type, time, address, body} 列表。

## sendSms

| 参数 | 必填 | 说明 |
|---|---|---|
| `phoneNumber` | ✅ | 目标号码（建议含国家代码） |
| `message` | ✅ | 内容（长短信自动分段） |
| `simSlot` | | 1 或 2；不传用默认卡 |

返回 `{"success": true, "message": "SMS sent to 10001 via SIM1 (1段): 内容"}`。

**实测（2026-12-24）**：`--sim-slot 1` 发给 10001，返回 `via SIM1 (1段)`；
落地查 `sms.py read --folder sent --json` 出现 id=2587 `[SIM1] ... 21:56:51 AppFunction 短信能力测试`。
→ `simSlot` 真正指定了卡槽。

## queryContactName

`{"phoneNumber": "10086"}` →
`{"name":"中国移动","tag":"客服","source":"yellowpage","found":true,"isOfficial":false,"isRisky":false,"isDefraud":false,"number":"10086"}`

黄页数据，可能有 `isRisky`/`isDefraud` 警示；未收录时 `found:false`。

## markAllAsRead / toggleSetting

- `markAllAsRead`：无参数，直接改所有为已读 —— 需用户确认。
- `toggleSetting`：`settingKey`（smart_sms/collapse_verification/hide_verification_lockscreen/open_trash_bin）+ `value`（true/false）。返回回读后的真实状态。

这两个会改用户状态，默认**不要动**，除非用户明确要求。
