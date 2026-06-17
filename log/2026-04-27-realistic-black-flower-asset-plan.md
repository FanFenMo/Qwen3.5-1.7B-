# 真实黑花图片资产接入计划

## 本次目标

用户反馈当前 UI 不够真实，黑花不应继续用程序绘制的近似图，而应直接使用用户提供的第二张黑花图片。当前聊天中能看到图片，但工具侧没有拿到该图片的本地文件路径，无法直接从消息中保存原始像素。因此本次先把程序改为优先加载项目内真实图片资产：`assets/black_flower_logo.png`。

## 实施方式

新增 `assets/` 目录，并在 PySide6 UI 中新增图片徽记组件。程序启动时优先查找 `assets/black_flower_logo.png`，存在则直接显示这张图片；如果不存在，才使用原来的 QPainter 绘制版作为 fallback，避免程序启动失败。

背景继续向参考图一靠拢，减少抽象绘制感，重点强化深色夜海、远岛、光柱、星环和蓝色极光。

## 用户需要补充

请把第二张黑花图保存为：

```text
E:\QWEN_demo\assets\black_flower_logo.png
```

保存后无需改代码，重新运行 `start.bat` 即可直接使用这张图。

如果希望背景也直接使用第一张真实场景图，请保存为：

```text
E:\QWEN_demo\assets\blackshore_background.png
```

程序会优先使用这张图作为暗色背景，再叠加动态星环、光柱和 UI 面板。

## 实际执行记录

已完成：

- 新增 `assets/` 目录和 `assets/README.md`。
- 修改 `src/qwen_rolebot/app_paths.py`，加入 `asset_dir`。
- 修改 `src/qwen_rolebot/qt_ui.py`，黑花徽记优先加载 `assets/black_flower_logo.png`，不存在时才使用内置绘制 fallback。
- 修改 `src/qwen_rolebot/qt_ui.py`，动态背景优先加载 `assets/blackshore_background.png`，不存在时使用程序绘制背景。
- 修改 `scripts/package_release.ps1`，release 打包会复制 `assets/`。
- 修改 `README.md`，记录两个图片资产的保存路径。

已验证：

```powershell
.\.venv\Scripts\python.exe -m compileall main.py src scripts
.\.venv\Scripts\python.exe .\scripts\smoke_test.py
$env:QT_QPA_PLATFORM='offscreen'; .\.venv\Scripts\python.exe -c "import sys; sys.path.insert(0, 'src'); from PySide6.QtWidgets import QApplication; from qwen_rolebot.qt_ui import QtRoleBotApp; app=QApplication([]); w=QtRoleBotApp(); w.resize(1220,760); w.show(); app.processEvents(); print(w.windowTitle()); w.close()"
.\scripts\package_release.ps1
.\.venv\Scripts\python.exe .\release\QwenRoleBot\scripts\smoke_test.py
```

结果：

- 编译通过。
- 核心 smoke test 通过。
- Qt 离屏启动通过。
- release smoke test 通过。

当前缺口：

聊天里的图片没有暴露成本地文件路径，所以还需要用户手动把第二张黑花图保存为 `assets/black_flower_logo.png`。保存后程序无需再改代码，会自动使用真实图片。

## 黑花图片已接入

用户重新发送黑花图片后，已通过图片生成工具保留图形并移除背景，再用本地像素处理移除连到图片边缘的浅色背景，最终写入：

```text
E:\QWEN_demo\assets\black_flower_logo.png
```

结果检查：

- `assets/black_flower_logo.png`：`RGBA`，尺寸 `1254 x 1254`，左上角透明。
- `release/QwenRoleBot/assets/black_flower_logo.png`：已同步，`RGBA`，尺寸 `1254 x 1254`。
- 新 UI 预览截图：`docs/ui_blackshore_with_cutout_logo.png`。

已重新执行：

```powershell
.\.venv\Scripts\python.exe -m compileall main.py src scripts
.\.venv\Scripts\python.exe .\scripts\smoke_test.py
.\scripts\package_release.ps1
.\.venv\Scripts\python.exe .\release\QwenRoleBot\scripts\smoke_test.py
```

验证结果均通过。
