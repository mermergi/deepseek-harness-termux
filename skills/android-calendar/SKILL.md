---
name: android-calendar
description: '读写本机 Android 系统日历（小米日历 com.android.calendar）：查日程、新建/修改/删除日程、创建生日/纪念日/倒数日、查节日与法定节假日。走日历 App 自己的 AppFunctions（cmd app_function），脚本自动处理 adb。'
whenToUse: '查看/创建/修改/删除这台手机的系统日历日程，或创建生日/纪念日/倒数日；不适用于飞书/企业微信/钉钉等云端日历（那些走连接器）。'
---

# Android 日历读写（android-calendar）

**走小米日历 App 自己注册的 AppFunctions**（`cmd app_function execute-app-function --package com.android.calendar`）。AppFunction 在日历 App 进程内执行，覆盖生日/纪念日/倒数日、倒计时提醒、闹钟提醒。

**脚本不要读进上下文，直接用 bash 调用。** 内置 adb 自动重连（`adb-auto`）。

## 快速开始

```bash
CAL="python3 $HOME/.dsh/skills/android-calendar/scripts/cal.py"

$CAL query --start 2026-01-01T00:00:00+08:00 --end 2026-12-31T23:59:59+08:00 [--keyword 词] [--max 20]
$CAL add --title '健身' --start '2026-12-09T20:00:00+08:00' --end '2026-12-09T21:00:00+08:00' \
     [--location 健身房] [--description 力量训练] [--rrule 'FREQ=WEEKLY;COUNT=2'] \
     [--reminder '30,10'] [--need-alarm] [--need-countdown] [--all-day]
$CAL update --id 12 --title '健身（改）' --location 家里
$CAL delete --id 12 --yes
$CAL birthday  --name 张三 --date 1990-05-20 [--date-type lunar] [--reminder -480]
$CAL countdown --content 高考 --date 2027-06-01 [--repeat-type yearly] [--remind-before-3day] [--reminder-time 08:00]
$CAL anniversary --content 结婚纪念日 --date 2020-10-01 [--remind-before-3day]
$CAL festivals --year 2027 --name 春节      # 节日
$CAL holidays --year 2027                    # 法定节假日
```

## 参数要点（AppFunction 形态）

- **时间都是 ISO 8601 带时区**：`2026-12-09T20:00:00+08:00`。
- **所有 AppFunction 参数都是字符串**：布尔传 `"true"`/`"false"`，数字传 `"20"`（脚本已处理）。
- `--reminder`：逗号分隔的分钟数，正数=提前多少分钟，如 `15,60,1440`；全天事件用负整数表示当天几点（`-480` = 当天 08:00）。想清空可用 `-1`（updateEvent 里）。
- `--need-alarm` 必须已有提醒时间才能开；`--need-countdown` 须非全天且提醒时间在 1~60 分钟之间。
- `rrule` 是 RFC 5545：`FREQ=WEEKLY;BYDAY=MO,WE,FR`、`FREQ=DAILY;COUNT=5`。
- `event_type`：0=普通日程，7=生日，8=纪念日，9=倒数日（`query` 输出里有）。
- 生日/纪念日/倒数日也可以 → `update --id`：生日只支持 标题/日期/提醒时间/闹钟提醒；纪念日/倒数日支持 标题/日期/描述/提前3天/提醒时间/闹钟提醒。
- `query` 的 `--keyword` 按标题、备注、地点全文匹配；`--max` ≤ 100。
- 时间范围是必填的：`queryEvents` 不接受空范围。

## 硬约束

1. **先读后写**：写之前 `query` 确认目标；写后回读。**未经用户明确要求，不写、不改、不删任何日程**。测试事件以 `__...TEST__` 命名并在同一轮删除。
2. `delete` 需要显式 `--yes`；`cleanup` 仅用于清测试事件（带 `--prefix` + `--yes`）。
3. 写不写得了看 App 的 AppFunction：`updateEvent` 仅支持本地日历日程（只读日历不可改）。
4. 日期约束：生日日期不能晚于今天（纪念日）或任意；倒数日目标日期不能早于今天；纪念日日期不能晚于今天。
5. app_function 调用失败时输出 `AppFunctionException`；脚本会原样透出错误。
6. adb 端口轮换 → `adb-auto` 自愈，不要手动扫端口。

## 验证状态（本机 2026-12-24 实测）

- `queryEvents`：返回 6 条真实日程（含 12-16 观影）。
- `createEvent` / `updateEvent` / `deleteEvent`：完整闭环通过（创建→回读→改→删）。
- `createBirthday`/`createCountdown`/`createAnniversary`：成功写出生日(event_type=7)、纪念日(8)、倒数日(9)，随后已删。
- `queryFestivals` / `queryLegalHolidays`：可用。
- 详细参数表与实测记录见 `references/fields.md`。
