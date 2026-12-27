# Android AppFunctions 技能（系统 App）

这六个 skill 让 dsh 在 Android/Termux 上直接调用**系统 App 自己注册的 AppFunctions**（`adb shell cmd app_function execute-app-function --package <pkg>`）读写本机数据。
不装插件、不走 content provider，也不依赖 Termux:API。

每个技能是一个 dsh skill 目录（`SKILL.md` + `scripts/` + 可选 `references/`）。把 `skills/<name>/` 复制（或软链）到 `$DSH_HOME/skills/`（默认 `~/.dsh/skills/`）即可被 skill 目录发现。

| Skill | 系统 App（package） | 入口脚本 | 能力 |
|---|---|---|---|
| [`android-calendar`](android-calendar/SKILL.md) | 小米日历 `com.android.calendar` | `scripts/cal.py` | 查/建/改/删日程；生日、纪念日、倒数日；节日与法定节假日 |
| [`android-contacts`](android-contacts/SKILL.md) | 联系人 `com.android.contacts` | `scripts/contacts.py` | 搜索联系人、通话记录、号码归属地、新建/修改、去重合并 |
| [`android-feedback`](android-feedback/SKILL.md) | 服务与反馈 `com.miui.bugreport` | `scripts/feedback.py` | 反馈领域/标签、提交反馈、看已提交反馈、追加回复、打开详情 |
| [`email`](email/SKILL.md) | 小米邮箱 `com.android.email` | `scripts/email.py` | 账号/文件夹/邮件列表与全文、附件、发/回复/转发/草稿、已读星标移动、同步 |
| [`termux-sms`](termux-sms/SKILL.md) | 短信 `com.android.mms` | `scripts/sms.py` | 读/发短信（SIM 卡槽、SMS/MMS/RCS、日期筛选）、号码黄页、全部已读、设置开关 |
| [`xiaomi-notes`](xiaomi-notes/SKILL.md) | 小米笔记 `com.miui.notes` | `scripts/notes.py` | 列出/搜索/读正文、新建笔记 |

## 系统版本（实测环境）

| 项 | 值 |
|---|---|
| 设备 | Redmi 2510DRK44C（代号 annibale） |
| Android | 17（SDK 37） |
| 系统 | HyperOS 4.0（`OS4.0.7.0.XPKCNXM`） |
| 安全补丁 | 2026-11-01 |
| 架构 | arm64 |
| 实测日期 | 2026-12-24（xiaomi-notes 2026-12-13） |

这些 AppFunction 是小米系统 App 自己注册的、没有公开文档的接口：只在上述 ROM / 版本上实测过。
换机、换 ROM、系统升级之后，函数集合与参数类型都可能变——先跑
`adb shell cmd app_function list-app-functions --package <pkg>` 看当前实际有哪些函数。

## 使用限制

1. **必须走 adb**。所有调用都是 `adb shell cmd app_function ...`（`com.android.shell` 身份）。
   手机要先开无线调试并与 Termux 的 adb 配对；端口会轮换，脚本内置 `adb-auto` 自动重连
   （`$PREFIX/bin/adb-auto`）。`adb devices` 里没有设备就先跑 `adb-auto`。
2. **只能用系统 App 已注册的 AppFunction**。能做什么以
   `adb shell cmd app_function list-app-functions --package <pkg>` 为准；没有对应函数的能力做不了（见第 6 条）。
3. **参数类型每个 App 不一样**，传错会收到
   `AppFunctionException ... should be the type of ... (code 1001)`：
   日历全是字符串；短信、反馈是 int / bool / long 混合；以 `list-app-functions` 的
   `dataTypeMetadata[].type` 为准。各脚本已按实测类型封装。
4. **返回形状**：`{"androidAppfunctionsReturnValue":[...]}`，单元素数组要 unwrap；不少字段还是
   JSON 字符串，要再 `json.loads`（脚本已处理）。如 `readSms` 返回的是中文文本，加 `--json` 才解析。
5. **写操作有真实副作用**：新建/修改/删除日程、发短信、提交反馈、合并联系人等，都要先得到用户明确同意，
   脚本硬性要求 `--yes`。测试数据用 `__...TEST__` 命名并在同一轮删掉。
6. **能力缺口（AppFunction 没提供的，做不了）**：
   - 邮箱：没有删除邮件的函数，需在 App 里手动删；
   - 小米笔记：不能删改、不能加图片，需在 App 里手动做；
   - 日历：`updateEvent` 只支持本地日历日程（只读日历不可改）；
   - 联系人：`contactsAutoMergeDuplicate` 会删联系人，必须用户确认后再跑。
7. **App 状态是前提**：邮箱要先登录账号；日历/联系人/短信/笔记都要求对应的系统 App 在（本机均为系统自带）。
8. **没有 termux-api 或 content provider 的保底通道**：原来 `termux-sms` 的
   termux-api 路（`termux-sms-list` / `termux-sms-send`）和 `android-calendar` 的 content provider
   回退（`show` / `raw`）都已删除，只保留 AppFunctions。
