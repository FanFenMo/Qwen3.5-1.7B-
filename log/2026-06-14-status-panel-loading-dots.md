# 右侧状态栏精简与加载动态提示执行记录

## 目标

根据截图反馈，右侧状态栏只保留角色图标、模型状态、CUDA 状态和当前角色。当前角色下面的 Adapter、界面模式、人设摘要、白名单说明不再显示。

模型加载或等待预热时，把静态提示改成动态省略号，让用户能看出程序仍在工作，而不是卡死。

## 执行计划

1. 精简 PySide6 右侧状态面板，只保留必要状态。
2. 调整 `update_role_summary`，只显示当前角色。
3. 新增加载动画计时器，模型预热中显示 `预热中.` / `预热中..` / `预热中...` 循环。
4. 聊天首条等待模型加载时同步使用动态状态文字。
5. 编译、smoke test，更新 release 源码副本。

## 结果

已完成。

右侧状态栏已精简：角色图标和角色名保留，下面只显示模型状态、CUDA 状态、当前角色。`Adapter`、`界面模式`、人设摘要、白名单说明都不再出现在右侧面板中。

模型加载和聊天等待状态已改成动态省略号。模型预热时状态会循环显示 `模型状态：预热中.`、`模型状态：预热中..`、`模型状态：预热中...`；聊天区底部状态也会同步显示 `等待预热.` / `生成中.` 这类动态提示。聊天气泡里的静态省略号已改成普通说明文字，避免两个地方都在显示点点。

为了避免首条消息时状态跳变，增加了 `chat_busy` 标记：如果模型预热先完成但回答还在生成，底部状态会继续显示 `生成中...`，不会提前变成“就绪”。

已同步到 `release/QwenRoleBot/src/qwen_rolebot/qt_ui.py`。

验证命令：

```powershell
.\.venv\Scripts\python.exe -m compileall src scripts main.py
.\.venv\Scripts\python.exe scripts\smoke_test.py
.\.venv\Scripts\python.exe -m compileall release\QwenRoleBot\src\qwen_rolebot\qt_ui.py
rg -n "Adapter：|界面模式：|白名单权限|等待预热\.\.\.|生成中\.\.\." src\qwen_rolebot\qt_ui.py release\QwenRoleBot\src\qwen_rolebot\qt_ui.py
```

验证结果：主目录编译通过，`smoke test passed`；release Qt 文件编译通过；旧的 Adapter、界面模式、白名单权限和静态等待省略号文案没有残留。
