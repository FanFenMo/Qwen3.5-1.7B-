# 参考图 UI 重做执行计划

## 本次目标

根据用户提供的两张参考图重做 PySide6 UI。第一张参考图的重点是黑海岸式夜间海面、孤岛观测站、巨大白色光柱、星环轨道、蓝色极光和岩石平台。第二张参考图的重点是黑色花形徽记，本次将把它转译为项目内的黑花信标图形。

## 实施方向

背景从原先的抽象数字雾，改为更接近参考图一的“海岸观测站”构图：底部海面和远岛轮廓，左侧岩岸剪影，中间偏右的白色光柱，顶部星环轨道与星点连接，远处蓝青色极光。色调整体更暗，减少普通霓虹感，保留冷白、冰蓝、蓝紫极光。

黑花徽记参考图二的成图视觉：黑色多瓣花、白色星形负空间、尖角几何外框、碎片化三角装饰。考虑到课程项目与可移植性，先用 Qt `QPainter` 绘制近似图形，不依赖外部图片文件；如果后续用户提供本地图片文件，再替换为真实图片资产。

## 验证计划

修改 `theme.py` 和 `qt_ui.py` 后运行 Python 编译检查、核心 smoke test、Qt 离屏启动检查，再重新生成 `release/QwenRoleBot` 并验证 release 内脚本。

## 实际执行记录

已完成以下改造：

- `src/qwen_rolebot/theme.py`：整体色调压暗，减少泛霓虹感，改为深海黑蓝、冷白光、冰蓝极光、星环线条。
- `src/qwen_rolebot/qt_ui.py`：动态背景改为参考图一的海岸观测站构图，包含海面、岩岸剪影、远岛、中央白色光柱、顶部星环轨道、星点连线、极光和潮汐线。
- `src/qwen_rolebot/qt_ui.py`：新增黑花徽记绘制组件，参考图二的黑色花形、白色星形负空间、几何尖角和碎片三角，不依赖外部图片文件。
- `docs/ui_blackshore_preview.png`：导出当前 UI 预览截图。
- `release/QwenRoleBot`：已重新整理，包含最新 UI 代码和预览文档。

已执行验证：

```powershell
.\.venv\Scripts\python.exe -m compileall main.py src scripts
.\.venv\Scripts\python.exe .\scripts\smoke_test.py
$env:QT_QPA_PLATFORM='offscreen'; .\.venv\Scripts\python.exe -c "import sys; sys.path.insert(0, 'src'); from PySide6.QtWidgets import QApplication; from qwen_rolebot.qt_ui import QtRoleBotApp; app=QApplication([]); w=QtRoleBotApp(); w.resize(1220,760); w.show(); app.processEvents(); print(w.windowTitle()); print(w.width(), w.height()); w.close()"
.\scripts\package_release.ps1
.\.venv\Scripts\python.exe .\release\QwenRoleBot\scripts\smoke_test.py
```

验证结果：

- 编译通过。
- 核心 smoke test 通过。
- Qt 离屏启动通过，窗口标题为 `黑海岸观测站 - Qwen3.5 本地角色 Bot`。
- release 内 smoke test 通过。
