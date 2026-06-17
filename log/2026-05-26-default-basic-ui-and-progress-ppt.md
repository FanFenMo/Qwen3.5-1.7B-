# 2026-05-26 默认基础 UI 与阶段汇报 PPT 执行记录

## 目标

把项目默认体验从“黑海岸动态 UI + 守岸人角色”调整为“基础本地聊天助手 + 简洁 UI”。黑海岸 UI 和守岸人角色保留为可选演示内容，避免课程展示时项目显得过度偏角色主题。

同时制作一份 5 分钟左右的课堂阶段汇报 PPT，口径控制在项目完成约 50%，重点展示基础链路、Python 技术栈、本地模型替换和下一步计划，不把所有实验性进度都塞进去。

## 计划

1. 检查当前入口、角色卡、启动脚本、README 和 release 打包脚本。
2. 新增默认角色“本地助手”，把它放在角色卡第一位；“守岸人”和黑海岸风格继续保留为可选。
3. 修改 `main.py`，让 `start.bat` 默认启动基础简洁 UI；新增 `start_blackshore.bat` 用于启动黑海岸 PySide6 动态 UI。
4. 更新 README 和技术栈清单，说明默认 UI、可选黑海岸 UI、默认角色和可选守岸人角色。
5. 生成课堂 50% 进度汇报 PPT，放入 `docs/`。
6. 运行语法检查与 smoke test，确认基础功能没有被改坏。

## 风险

基础 UI 选择保守的 Tkinter 入口，优点是依赖少、启动稳、适合明天课堂展示；缺点是视觉效果不如 PySide6 动态 UI。黑海岸 UI 仍可通过单独脚本展示，避免丢失之前的工作成果。

## 执行结果

已完成。

- `main.py` 默认启动基础简洁 UI；需要黑海岸动态 UI 时使用 `start_blackshore.bat` 或 `main.py --ui blackshore`。
- `config/role_cards.json` 和 `src/qwen_rolebot/role_cards.py` 已新增默认角色“本地助手”，守岸人保留为可选角色。
- `src/qwen_rolebot/ui.py` 已把基础界面标题和助手标签改为通用本地聊天助手。
- `README.md`、`docs/tech_stack_feature_checklist.md` 和 `scripts/package_release.ps1` 已同步说明与打包逻辑。
- 已生成课堂阶段汇报 PPT：`docs/qwen-rolebot-50pct-progress.pptx`，共 6 页，口径为项目约 50% 进度。
- 已重新整理 `release/QwenRoleBot`，其中包含默认 `start.bat` 和可选 `start_blackshore.bat`。

## 验证

- `python -m compileall main.py src scripts` 通过。
- `main.choose_ui_mode([])` 返回 `simple`，`main.choose_ui_mode(["--ui", "blackshore"])` 返回 `blackshore`。
- 默认角色卡第一项为“本地助手”。
- 根目录 `scripts/smoke_test.py` 通过。
- release 目录 `scripts/smoke_test.py` 通过。
- PPT 构建成功，导出大小 34210 bytes；渲染布局检查结果为 0 errors / 0 warnings。
