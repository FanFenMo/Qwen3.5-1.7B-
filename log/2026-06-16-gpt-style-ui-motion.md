# GPT 风格 UI 与动效优化记录

## 目标

按照商业大模型工作台方向优化 PySide6 动态界面，让视觉更接近 GPT 风格：中性深色、低噪声背景、清晰层级、克制按钮和输入框。页面切换从直接切页改成渐隐渐出，并保留轻微阶梯入场。鼠标悬停在导航、按钮和角色徽记等重点模块时，模块会轻微放大并上浮。

## 执行内容

1. 将 `theme.py` 的主色从青蓝科幻感调整为 GPT 式中性深色，主操作按钮使用低饱和绿色。
2. 新增 `SurfacePanel`，让聊天页顶部角色工具条和底部输入区更像商业 AI 工具的工作表面。
3. 新增 `HoverLiftFilter`，为导航、按钮和角色徽记提供连贯的 hover 几何动画。
4. 将页面切换改为旧页淡出、新页淡入，并对新页顶层控件做约 42ms 间隔的阶梯式入场。
5. 降低动态背景的轨道、星点和流光存在感，去掉明显轨道环和底部波线，保留安静的深色环境层次。
6. 调整聊天记录 HTML 样式，弱化高亮色，使用更接近 GPT 的“发言者 + 正文”阅读节奏。
7. 同步 `release/QwenRoleBot` 中的 `qt_ui.py` 和 `theme.py`。

## 验证

已运行：

```powershell
.\.venv\Scripts\python.exe -m compileall src main.py
.\.venv\Scripts\python.exe scripts\smoke_test.py
.\.venv\Scripts\python.exe -m compileall release\QwenRoleBot\src release\QwenRoleBot\main.py
```

结果：源码编译通过，`smoke test passed`，release 源码编译通过。
