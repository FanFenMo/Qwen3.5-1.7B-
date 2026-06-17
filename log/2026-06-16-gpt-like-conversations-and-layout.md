# GPT-like conversations and layout polish

- 微调训练页退回直铺表单样式，恢复参数、路径和训练输出常驻可见。
- 角色卡与资料采集页保留点击小标题弹出详情的交互，但入口改为竖向铺满排列。
- 聊天页新增会话选择、新对话、清除历史功能。
- 数据库新增 chat_conversations，并给 chat_messages 增加 conversation_id。
- 首次提问会自动概括为当前会话标题，旧聊天记录会迁移到历史对话。
- 同步更新 release/QwenRoleBot 源码并通过 compileall 与 smoke test。
