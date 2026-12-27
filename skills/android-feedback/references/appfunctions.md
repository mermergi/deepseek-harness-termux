# BugReport AppFunction 参考（com.miui.bugreport）

`adb shell cmd app_function list-app-functions --package com.miui.bugreport`
共 6 个，前缀 `com.miui.bugreport.osbot.BugReportToolFunctions#`。

## 参数类型（重要：混合类型）

| 函数 | 参数 |
|---|---|
| get_domains | problemClass:int |
| get_tags | problemClass:int, domain:string |
| get_feedback_list | limit:int |
| submit_feedback | description:string, problemClass:int, domain:string, tagId:string, **needLog:boolean**, attachmentPaths:string, contactInfo:string, **occurrenceTime:long** |
| add_reply | **feedbackId:long**, message:string, attachmentPaths:string |
| open_feedback_detail | **feedbackId:long** |

传错类型报 `AppFunctionException ... should be the type of ... (code 1001)`。

## 返回形态

统一：`{"success": true, "payload": "<json string>", "message": "success"}`。
`payload` 是字符串，需再 `json.loads`（脚本已解析）。

### get_domains → payload
`{"problemClass":1,"domains":["锁屏、壁纸、桌面", ..., "笔记", ...]}`（问题反馈 108 个领域）

### get_tags → payload
`{"problemClass":1,"domain":"笔记","tags":[{"tagId":"197","label":"笔记丢失"}, ..., {"tagId":"205","label":"其他"}]}`
- 问题反馈(1) 的 笔记 领域：197 笔记丢失 / 198 笔记同步失败 / ... / 205 其他
- 建议反馈(2) 的 笔记 领域：只有一个 tagId=30 label=笔记

### get_feedback_list → payload
`{"feedbacks":[{feedbackId,title,descriptionPreview,submitTime,displayStatus,statusSource,newStatusCount,hasNewReply,canReply}],"returned":3,"total":3}`

### submit_feedback → payload
`{"status":"queued","message":"反馈已加入提交队列，系统将继续处理","newUserTagId":30}`
成功即入队（异步），随后 get_feedback_list 可见新的 feedbackId。

### add_reply / open_feedback_detail
- add_reply：`message` 与 `attachmentPaths` 至少一个。
- open_feedback_detail：打开该 feedbackId 的详情页（会拉起 App 界面）。

## 实测（2026-12-24）

- `get_domains` / `get_tags` / `get_feedback_list` 均正常返回。
- 用这个能力提交了一条建议反馈（problemClass=2, domain=笔记, tagId=30）：
  「小米笔记的 AppFunction 只有 findNotes/getNotes/showNote/createNote 四个，没有 deleteNote…」
  → `{"status":"queued"}`，feedbackId **127581104**，get_feedback_list 里可见（displayStatus=已提交）。
- 踩坑记录：needLog 传字符串 → 1001，要 bool；occurrenceTime 传字符串 → 1001，要 int(long)。
