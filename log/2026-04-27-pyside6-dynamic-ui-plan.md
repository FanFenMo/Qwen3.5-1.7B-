# PySide6 动态黑海岸风格 UI 执行计划

## 本次目标

把当前 Tkinter UI 升级为 PySide6 动态界面，保留现有业务逻辑不重写。新界面参考“黑海岸”的氛围做原创转译：更暗的深海黑蓝色调、数字海雾、地下星图、信标连线、潮汐波形、玻璃面板，以及原创黑花信标徽记。目标是让程序从课程演示工具变成更像现代桌面产品的本地 AI 终端。

## 实施内容

新增 PySide6 作为 GUI 框架，新增 `src/qwen_rolebot/qt_ui.py` 作为主界面入口，`main.py` 默认启动新 UI。旧 Tkinter UI 保留为备用入口，避免新界面出问题时影响课程验收。

新增主题模块，集中管理暗色配色、QSS 样式、字体、间距和原创黑花信标绘制。动态背景用 Qt 的 `QPainter` 和 `QTimer` 实现，包括缓慢漂移的数字雾、星点、潮汐线、信标连线和黑花呼吸光效。聊天消息用现代暗色气泡呈现，模型加载时显示动态潮汐状态。

主界面改为现代工作台布局：左侧导航栏包含聊天、角色卡、微调训练、日志；中间是聊天主区域；右侧是角色卡、模型状态、CUDA 状态和工具白名单状态。登录页改成暗色动态背景与居中玻璃登录面板。

现有模块继续复用：`AuthService` 负责登录注册，`Database` 负责 SQLite，`RoleCardService` 负责角色卡，`LocalLLM` 负责 Qwen3.5 推理，`ToolExecutor` 负责白名单电脑操作，`train_qwen_lora` 负责 QLoRA 微调。推理和训练放后台线程，避免 UI 卡死。

## 验证计划

先运行语法检查和核心 smoke test，确认业务模块没有被 UI 改坏。然后做 PySide6 导入检查，确认 `main.py` 能解析新入口。再重新整理 `release/QwenRoleBot`，从 release 脚本跑 smoke test，确认相对路径、模型目录、数据库目录、日志目录仍正常。

## 约束

黑花徽记做原创设计，不直接复制鸣潮官方 Logo、角色、截图或 UI。动态效果保持克制，优先稳定演示，不做过重粒子系统，避免影响本地 Qwen3.5 推理。

## 实际执行记录

普通 PyPI 源安装 PySide6 时出现网络超时，随后改用清华 PyPI 镜像成功安装：

```powershell
.\.venv\Scripts\python.exe -m pip install PySide6 -i https://pypi.tuna.tsinghua.edu.cn/simple --default-timeout 120
```

已安装版本：

- `PySide6 6.11.0`
- `PySide6_Addons 6.11.0`
- `PySide6_Essentials 6.11.0`
- `shiboken6 6.11.0`

已新增或修改：

- `src/qwen_rolebot/theme.py`：深色主题、QSS 样式和配色。
- `src/qwen_rolebot/qt_ui.py`：PySide6 动态界面，包含动态背景、黑花信标、登录页、聊天页、角色卡页、训练页和日志页。
- `main.py`：默认启动 PySide6 UI；如果 PySide6 不可用则回退旧 Tkinter UI。
- `requirements.txt`：加入 `PySide6`。
- `README.md`：补充动态 UI 与回退说明。
- `release/QwenRoleBot`：已重新整理，包含最新 UI 文件和模型文件。

已执行验证：

```powershell
.\.venv\Scripts\python.exe -m compileall main.py src scripts
.\.venv\Scripts\python.exe -c "import PySide6; print(PySide6.__version__)"
.\.venv\Scripts\python.exe .\scripts\smoke_test.py
$env:QT_QPA_PLATFORM='offscreen'; .\.venv\Scripts\python.exe -c "import sys; sys.path.insert(0, 'src'); from PySide6.QtWidgets import QApplication; from qwen_rolebot.qt_ui import QtRoleBotApp; app=QApplication([]); w=QtRoleBotApp(); print(w.windowTitle()); print(w.width(), w.height()); w.close()"
.\scripts\package_release.ps1
.\.venv\Scripts\python.exe .\release\QwenRoleBot\scripts\smoke_test.py
```

验证结果：

- 编译通过。
- 核心 smoke test 通过。
- PySide6 主窗口离屏构造通过，窗口标题为 `黑海岸终端 - Qwen3.5 本地角色 Bot`。
- release 目录已重新生成，大小约 `11.25 GB`。
