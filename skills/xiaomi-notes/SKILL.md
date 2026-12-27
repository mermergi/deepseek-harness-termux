---
name: xiaomi-notes
description: '读写本机小米笔记：列出/搜索/按 id 读正文、新建。走系统 AppFunctions，脚本自动处理 adb 连接。'
whenToUse: '查看/搜索/读取/新建本机小米笔记；不适用于其他笔记 App 或云端笔记。'
---

# 小米笔记读写

**脚本不要读进上下文，直接用 bash 调用路径。** 内置 adb 自动重连，无需手动连接。

```bash
NOTES="python3 $HOME/.dsh/skills/xiaomi-notes/scripts/notes.py"
$NOTES list [--max N]                      # 最近笔记（默认 20）
$NOTES search <词> [--max N]               # 标题+正文搜索
$NOTES get <id> [id...]                    # 按 id 读正文
$NOTES create --title '标题' --content '正文' [--folder-id N] --yes
```

约束：
- 新建须先向用户确认再加 `--yes`。
- 无删除/修改函数，删改请让用户在 App 里手动做。
- 写不了图片（含附件），插图请让用户在 App 里手动做。
