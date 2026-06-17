# Qwen3.5 聊天提速执行记录

## 本次目标

实现用户确认的“聊天提速约 50%”方案：后台预热模型、缩短默认输出、减少每次带入模型的历史上下文，并把完整聊天记录压缩成长期记忆摘要，避免越聊越慢。

## 实施计划

新增 SQLite 长期记忆摘要表，完整聊天仍保存在 `chat_messages`，模型只使用摘要和最近少量对话。

将 `LocalLLM` 默认 `max_new_tokens` 从 256 调整为 128，将真实模型上下文从最近 6 条缩为最近 4 条。为真实模型增加 `preload()`，登录进入主界面后后台加载模型。

PySide6 UI 右侧模型状态增加“预热中 / 已就绪 / 加载失败”，聊天输入旁显示“就绪 / 处理中 / 已完成”。继续保留并发 busy 文案“我在处理...请等我一下”。

## 验证计划

运行 `compileall`、`smoke_test.py`、长期记忆摘要脚本验证、Qt 离屏 smoke。最后同步 `release/QwenRoleBot`。

## 实际执行记录

已新增 `chat_memory` 表，完整聊天仍保存在 `chat_messages`。新增 `MemoryService` 负责轻量摘要，摘要会记录用户偏好、项目方向、常用任务和近期关注点。模型每次只读取“长期记忆摘要 + 最近 4 条消息”，而不是把更多历史全部塞进 prompt。

已把 `LocalLLM` 默认 `max_new_tokens` 从 256 调整为 128。真实模型上下文从最近 6 条缩为最近 4 条，并压缩 system prompt 字段长度。`LocalLLM` 新增 `preload()` 和 `is_loaded()`，用于 UI 后台预热。

PySide6 主界面进入工作台后会后台预热模型，右侧状态显示“等待预热 / 预热中 / Qwen3.5 已就绪 / 加载失败”。聊天输入旁新增状态文字，发送后显示“处理中...”，完成后显示“已完成”。并发 busy 文案保持为 `我在处理...请等我一下`。

Tkinter 备用界面也接入了长期记忆摘要和最近 4 条上下文，保证 PySide6 不可用时行为一致。

README 已补充“速度优化与记忆”说明。

## 已执行验证

```powershell
.\.venv\Scripts\python.exe -m compileall main.py src scripts
.\.venv\Scripts\python.exe .\scripts\smoke_test.py
.\scripts\package_release.ps1
.\.venv\Scripts\python.exe .\release\QwenRoleBot\scripts\smoke_test.py
```

额外验证了长期记忆摘要生成，结果能识别“速度”“守岸人微调”“release 可移植”“日志”等用户关注点。Qt 离屏 smoke 通过，日志显示白名单工具请求只带 `history_items=4`，且不触发真实模型慢生成：

```text
ui.preload.start
llm.preload.skip ...
ui.chat.send chars=4 role=守岸人
llm.chat.start chars=4 role=守岸人 history_items=4
llm.chat.tool_request name=get_time
ui.chat.worker.done used_real_model=False
```

## 当前预期

第一次进入界面后模型会在后台预热；如果用户等到右侧显示“Qwen3.5 已就绪”再提问，就不会把首次加载时间算进第一条回复。普通真实模型回复默认生成上限减半，历史上下文也缩短，预期比之前 256 tokens + 12 条历史的配置明显更快。
