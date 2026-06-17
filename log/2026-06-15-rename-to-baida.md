# 项目名称改为“百答”

## 目标

用户觉得“本地 AI 助手”太普通，“灵枢阁”也还不够合适，最终决定把应用名称改为“百答”。这次只做名称层面的调整，不改业务逻辑、模型、角色卡和数据库结构。

## 执行内容

把 PySide6 主界面窗口标题、登录页标题、左侧导航标题，以及备用 Tkinter 入口标题都改为“百答”。README 的项目标题和动态界面说明也同步改名。右侧状态面板中原来的“当前灵枢”改成更通用的“当前角色”，避免名字过度绑定。

## 验证

改完后运行 Python 编译检查，并同步到 `release/QwenRoleBot`。

## 结果

已完成。

PySide6 主界面窗口标题、登录页标题、左侧导航标题已经改为“百答”；备用 Tkinter 入口也同步改名为“百答 - Qwen3-1.7B”。登录页小字改成“Qwen3-1.7B 本地运行”，避免出现两个产品名。

README 的项目标题和动态界面说明已同步改成“百答”。右侧状态面板标题从“当前灵枢”改成“当前角色”，更通用一些。

验证结果：

- `.\.venv\Scripts\python.exe -m compileall src scripts main.py` 通过。
- `.\.venv\Scripts\python.exe scripts\smoke_test.py` 通过。
- smoke test 后再次清理测试聊天，删除 1 条新生成的测试消息。
- 已同步到 `release/QwenRoleBot`，并对 release 中的源码编译通过。
