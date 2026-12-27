# 日历 AppFunction 字段与实测记录

## 访问通道（AppFunctions）

`adb shell cmd app_function execute-app-function --package com.android.calendar --function <id> --parameters '<json>'`

函数命名空间：`com.miui.calendar.ai.tool.functions.CalendarToolFunctions#<name>`。
`adb shell cmd app_function list-app-functions --package com.android.calendar` 可列出全部 10 个。

| AppFunction | 说明 | 关键参数（全部是字符串） |
| --- | --- | --- |
| `queryEvents` | 按时间范围查日程，返回 id/标题/时间/地点/描述/是否全天/has_reminder/event_type | startTime, endTime, keyword?, maxResults |
| `createEvent` | 创建普通/重复日程 | title, startTime, endTime, isAllDay, location, description, rrule, reminder, needAlarm, needCountdown |
| `updateEvent` | 修改日程（仅本地日程） | eventId + 任一字段（reminder 传 -1 清空；remindBefore3Day/reminderTime 仅纪念日/倒数日） |
| `deleteEvent` | 按 eventId 删除 | eventId |
| `createBirthday` | 生日（全天，每年重复，event_type=7） | name, date(yyyy-MM-dd), dateType(solar/lunar), useYear, reminder（负=当天时点，如 -480→08:00）, needAlarm |
| `createCountdown` | 倒数日（全天，event_type=9，date 不能早于今天） | content, date, repeatType(once/monthly/yearly), remindBefore3Day, reminderTime(HH:mm), needAlarm |
| `createAnniversary` | 纪念日（全天，每年重复，event_type=8，date 不能晚于今天） | content, date, dateType, remindBefore3Day, reminderTime, needAlarm |
| `queryFestivals` | 节日查询 | year, month, name |
| `queryLegalHolidays` | 法定节假日查询 | year, month, name |

要点：
- 返回 `{"androidAppfunctionsReturnValue":[...]}`，字段是**单元素数组**（unwrap 后取值）；`events` 字段是 JSON 字符串。
- `createEvent` 返回 `{success, message:"{\"total\":1,\"events\":[...]}"}`，message 里就有新 event_id。
- `event_type`：0 普通，7 生日，8 纪念日，9 倒数日。
- 时间格式是 **ISO 8601 带时区**（`2026-12-09T20:00:00+08:00`）。
- 参数类型全是字符串：传 `"true"` 不能传 `true`（否则 1001 类型错）。

## 实测环境快照（2026-12-24）

- Redmi 2510DRK44C（annibale）/ Android 17 / SDK 37 / HyperOS 4.0（OS4.0.7.0.XPKCNXM）/ arm64；uid 10436，非 root；adb 无线调试 `127.0.0.1:<轮换端口>`。
- 本地日历 `_id=1`。
- 所有 `__...TEST__` 测试事件均已删除，回查无残留。
