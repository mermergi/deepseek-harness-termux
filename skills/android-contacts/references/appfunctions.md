# 联系人 AppFunction 参考（com.android.contacts）

`adb shell cmd app_function list-app-functions --package com.android.contacts` 共 6 个函数，分三个前缀组：

| 函数 | functionId |
|---|---|
| searchContacts | `com.android.contacts.tool.ContactsSearchFunctions#searchContacts` |
| searchPhoneLocation | `com.android.contacts.tool.ContactsManageFunctions#searchPhoneLocation` |
| manageContacts | `com.android.contacts.tool.ContactsManageFunctions#manageContacts` |
| contactsAutoMergeDuplicate | `com.android.contacts.tool.ContactsManageFunctions#contactsAutoMergeDuplicate` |
| contactsOpenMergePage | `com.android.contacts.tool.ContactsManageFunctions#contactsOpenMergePage` |
| callLogList | `com.android.contacts.tool.CallLogFunctions#callLogList` |

## searchContacts

参数 `query`（必填）：姓名 / 拼音全拼 / 拼音首字母 / 手机号 / 邮箱 / 昵称 / 公司 / 职位。

返回（实测，count=1 时 contacts 是单 dict，多条是 list）：
```json
{"status":"found","count":1,"contacts":{"contactId":15,"name":"张老师","phones":[],"emails":[],
 "nickname":"","title":"","company":""}}
```

## callLogList

| 参数 | 说明 |
|---|---|
| limit | 1-200，默认 20（整数） |
| query | 号码或联系人姓名（模糊） |
| type | incoming / outgoing / missed |
| startDate / endDate | `YYYY-MM-DD` 或 `YYYY-MM-DD HH:mm` |

实测返回：
```json
{"status":"found","count":2,"entries":[{"id":1055,"number":"14792575498","name":"",
 "type":"missed","durationSec":59,"date":"2026-12-23 09:45:28"}]}
```

## searchPhoneLocation

`{"phoneNumber":"10086"}` → `{"status":"not_found","operator":"","location":""}`
（离线归属库；10086 实测 not_found —— 不是错误，是没收录。）

## manageContacts (create / update)

| 参数 | 说明 |
|---|---|
| action | `create` 或 `update`（必填） |
| contactId | update 必填，从 searchContacts 拿 |
| name | create 必填；update 可选 |
| phone / oldPhone / deletePhone | 手机号码的设置、替换、删除 |
| email / oldEmail / deleteEmail | 邮箱 |
| company / title / nickname | 公司、职位、昵称（传空字符串清除） |

## contactsAutoMergeDuplicate / contactsOpenMergePage

- `contactsAutoMergeDuplicate`：自动合并**完全重复**的联系人，并返回 `hasPending`。
- `hasPending=true` 时问用户，同意后 `contactsOpenMergePage` 打开手动合并界面。
- 两个都是写操作，需用户明确同意。
