---
name: android-feedback
description: '向小米「服务与反馈」提交问题反馈/建议、查看自己提交过的反馈、给反馈追加回复、打开反馈详情。走反馈 App 的 AppFunctions（com.miui.bugreport），脚本自动处理 adb。'
whenToUse: '用户想给小米反馈问题或提功能建议、查看已提交反馈的进度、或要给已有反馈追加回复时。'
---

# 小米反馈（android-feedback）

**走「服务与反馈」App（`com.miui.bugreport`）的 AppFunctions**：`cmd app_function execute-app-function --package com.miui.bugreport`。
命名空间 `com.miui.bugreport.osbot.BugReportToolFunctions#<name>`。

## 常用命令

```bash
FB="python3 $HOME/.dsh/skills/android-feedback/scripts/feedback.py"

$FB domains                        # get_domains：问题反馈(1) 的领域列表（108 个）
$FB domains --problem-class 2      # 建议反馈(2) 的领域列表
$FB tags --domain 笔记             # get_tags：该领域下的问题标签（含 tagId）
$FB tags --problem-class 2 --domain 笔记
$FB list --limit 10                # get_feedback_list：自己提交的反馈
$FB open --feedback-id 127581104   # 打开反馈详情页
$FB reply --feedback-id 127581104 --message '补充说明' --yes   # 追加回复
$FB submit --description '...' --problem-class 2 --domain 笔记 --tag-id 30 --yes
```

## submit 的强制流程（App 自身强制）

1. `domains`（problemClass 1=问题反馈 / 2=建议反馈）→ 选 `domain`
2. `tags --problem-class <同一类> --domain <domain>` → 选 `tagId`
3. 向用户确认：**是否同意提交、是否抓取并上传日志（needLog）、是否有相关图片（最多 3 张）、是否提供联系方式**
4. 再 `submit`（必带 `--yes`）

`submit` 参数：`description`、`problemClass`（1=Bug 2=建议，3 会报错）、`domain`、`tagId`、
`needLog`（**用户明确同意抓日志才 true，未明确答复不得调用**）、`attachmentPaths`（content:// URI，逗号分隔 ≤3）、
`contactInfo`（用户自愿提供）、`occurrenceTime`（毫秒时间戳，默认当前时间）。

## 关键坑

1. **参数类型是混合的（和日历那套不一样）**：`problemClass`/`limit` 是 int、`needLog` 是 **bool**、`occurrenceTime`/`feedbackId` 是 **long(int)**、`tagId` 是 string。传错类型报 1001。
2. 返回是 `{success, payload: "<json string>", message}` —— payload 要再 `json.loads`（脚本已解析）。
3. `submit_feedback` 成功返回 `{"status":"queued","message":"反馈已加入提交队列..."}`（异步队列，不是立刻发送）。
4. **未获用户明确同意不要 submit / reply**；`--yes` 是硬门槛。
5. `add_reply` 的 `message` 和 `attachmentPaths` 至少一个。
6. 反馈列表含历史、可能含隐私内容，只打印用户要看的部分。

## 参考

`references/appfunctions.md`：6 个函数的完整参数表、返回样例、实测记录。
