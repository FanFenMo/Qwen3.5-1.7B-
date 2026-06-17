# PySide6 登录页残影修复记录

## 问题

用户截图显示进入聊天页后，聊天面板背后仍然残留登录页的玻璃面板，可以看到“黑海岸观测站”、账号输入框和登录按钮的影子。

## 原因

`QtRoleBotApp._clear_content()` 只删除了当前 layout 的直接 widget。登录页中间面板放在一个嵌套 `QHBoxLayout` 里，外层 item 是 layout，不是 widget，所以旧登录面板没有被递归删除。

## 修复计划

改造 `_clear_content()`，递归清理 layout 中的子 layout 和 widget。顺手给聊天状态标签固定宽度，避免“就绪”文字在输入框和发送按钮之间被挤压。

## 实际执行记录

已修改 `src/qwen_rolebot/qt_ui.py`：

```text
_clear_content()
_clear_layout()
```

现在清理页面时会递归删除子 layout 和其中的 widget。登录页里的中间玻璃面板不再残留到聊天页后方。

同时给 `chat_stage` 设置固定宽度和居中对齐，避免底部“就绪 / 处理中 / 已完成”状态文字被输入框和发送按钮挤压。

## 验证结果

已执行：

```powershell
.\.venv\Scripts\python.exe -m compileall main.py src scripts
.\.venv\Scripts\python.exe .\scripts\smoke_test.py
.\scripts\package_release.ps1
.\.venv\Scripts\python.exe .\release\QwenRoleBot\scripts\smoke_test.py
```

Qt 离屏验证显示，登录页切换到工作台后，内容区不再存在 `用户名`、`密码`、`登录` 这些旧登录控件：

```text
placeholders= ['', '', '', '']
buttons= ['聊天', '角色卡', '微调训练', '日志', '退出登录', '刷新日志', '开始 QLoRA 训练', '保存角色卡', '刷新历史', '发送']
qt clear content ok
```

release 已同步。
