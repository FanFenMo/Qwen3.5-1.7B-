# 聊天历史角色名显示修复记录

## 问题

在 PySide6 动态界面的聊天页切换角色卡后，历史聊天中的所有 assistant 名称都会被刷新成当前角色卡名称。实际期望是：历史消息应该保留发送时绑定的角色名，切换下拉框只改变当前输入目标和右侧角色状态，不应该改写既有聊天记录的显示标签。

## 原因

`Database.get_recent_messages()` 原先只返回 `sender`、`content` 和 `created_at`，没有返回每条消息的 `role_card_id` 或角色名。Qt 聊天历史渲染时只能使用当前下拉框对应的角色名作为所有 assistant 消息的显示名，因此切换角色后会造成历史标签被覆盖。

## 修复

1. `get_recent_messages()` 增加 `LEFT JOIN role_cards`，返回每条消息的 `role_card_id` 和 `role_name`。
2. Qt 聊天历史渲染时，assistant 消息优先使用该条消息自己的 `role_name`，不再统一使用当前角色名。
3. 发送消息后如果用户在生成过程中切换角色，回复仍会保存到发送时的角色卡下，避免异步完成时写入错误角色。
4. 已同步修复到 `release/QwenRoleBot` 源码副本。

## 验证

已运行：

```powershell
.\.venv\Scripts\python.exe -m compileall src main.py
.\.venv\Scripts\python.exe scripts\smoke_test.py
.\.venv\Scripts\python.exe -m compileall release\QwenRoleBot\src release\QwenRoleBot\main.py
```

结果：源码编译通过，`smoke test passed`，release 源码编译通过。另用临时 SQLite 数据库模拟两个不同角色的历史消息，确认查询结果会分别返回各自的角色名。
