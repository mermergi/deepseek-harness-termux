---
name: termux-sms
description: '在 Android/Termux 上查、筛、发短信：走短信 App（com.android.mms）的 AppFunctions（sms.py：readSms/sendSms/queryContactName/markAllAsRead/toggleSetting），支持 SIM 卡槽、SMS/MMS/RCS、日期筛选。发送有真实副作用，须先确认。'
whenToUse: '用户要查短信（按号码/关键词/日期筛、找验证码或平台通知）、发短信（可指定 SIM 卡槽）、查号码黄页/风险时'
---

# 短信（com.android.mms AppFunctions）

**走短信 App（`com.android.mms`）自己注册的 AppFunctions**（`cmd app_function execute-app-function --package com.android.mms`）。
脚本自动处理 adb 连接（`adb-auto`）。**铁律：`success=true` 不算数，成功以落地证据为准。**

**副作用：** `sms.py send` 真实发短信，可能产生费用或打扰对方。执行前确认号码与内容；测试用客服号 10001/10086。

## 常用命令

```bash
SMS="python3 $HOME/.dsh/skills/termux-sms/scripts/sms.py"

$SMS read --folder inbox --limit 20                 # 读：inbox/sent/all
$SMS read --folder all --keyword 取件 --limit 10     # 关键词
$SMS read --folder inbox --phone 10086 --sim-slot 2  # 号码 + 卡槽
$SMS read --folder inbox --start 2026-12-20 --end 2026-12-25
$SMS read --folder inbox --limit 5 --json            # 转结构化 JSON（id/simSlot/type/time/address/body）
$SMS read --folder all --types sms                   # 只要 SMS（sms,mms,rcs）
$SMS contact --phone 10086                           # 查黄页：name/tag/source/isRisky/isDefraud
$SMS send --phone 10001 --message '内容' --sim-slot 1 --yes   # 发（需 --yes + 先确认）
```

## 关键陷阱

1. 要指定卡槽用 `sms.py --sim-slot`（`simSlot` 是 **Int** 1 或 2）。
2. **短号客服（10086/10001）可能不回执**——不回执 ≠ 没发出。
3. **`sms.py` 的参数类型是混合的**：`limit`/`simSlot` 传**整数**（不是字符串，传字符串报 1001）。和日历 AppFunction 全字符串不同。
4. `readSms` 的返回是一段**中文文本**（`Found N message(s)...`），不是 JSON——`--json` 才解析。MMS 的 Subject 是乱码（GBK 内容）。

## 成功判定（落地验证）

发短信后查 sent：`sms.py read --folder sent --limit 5 --json`，须见目标号码+当前时间+内容；`sms.py` 的 success=true 不算数，要看到 sent 里有。
（实测：`sms.py send --phone 10001 --sim-slot 1` 后 sent 出现 `[SIM1] ... 2026-12-24 21:56:51 AppFunction 短信能力测试`，id=2587。）

## 按需参考（用 read 工具取）

| 文件 | 什么时候读 |
|---|---|
| `references/appfunctions.md` | 短信 AppFunction 完整参数表、实测返回格式、更多细节 |
