# 通用流动角色 UI 优化记录

## 目标

把当前 PySide6 动态界面从“黑海岸/守岸人专属视觉壳子”调整为所有角色卡都能使用的通用角色工作台。界面仍保留暗色、流动、轻科技的高级感，但不再依赖鸣潮黑海岸背景图作为默认识别点，也不再让普通角色显示“黑花信标”一类专属称呼。

## 执行计划

1. 梳理 `qt_ui.py` 和 `theme.py` 中写死的黑海岸文案、右侧徽记、聊天称呼和背景资源。
2. 将动态背景改成通用的流光、星点、细线和柔性轨道风格。若本地有背景图，只作为低透明纹理叠加，不作为主体。
3. 将窗口标题、登录页、侧栏标题、右侧状态面板和聊天占位词改为通用角色终端表达。
4. 右侧徽记做成角色通用：守岸人/黑海岸角色继续显示黑花图片，其他角色显示由角色名生成的抽象流光徽记。
5. 根据当前角色刷新聊天称呼、输入提示和右侧角色摘要，让每张角色卡都像一等公民。
6. 运行编译和 smoke test，并同步 release 源码副本。

## 风格说明

新的默认视觉方向是“Flow Console”：深色底、冷白/青蓝细线、柔和流光、低噪点星点、半透明玻璃面板。它应该更简约、更现代，也更适合本地助手、软件架构师、守岸人、璃月等不同角色共享。

## 结果

已完成。

本次把 PySide6 动态界面从“黑海岸专属外壳”调整为“流光角色工作台”。窗口标题、登录页、侧栏标题、右侧状态面板和聊天输入提示都已改为角色通用表达。旧的 `start_blackshore.bat` 仍兼容，新增 `start_flow.bat` 作为更准确的动态 UI 启动脚本。

动态背景现在先绘制通用深色流光场，再绘制流动轨道、星点、细线和底部流线。如果存在 `assets/flow_background.png`，会优先作为低透明纹理叠加；如果只有旧的 `assets/blackshore_background.png`，也只会作为低透明纹理，不再作为主体背景。

右侧徽记改为角色通用组件 `RoleSigil`。守岸人、黑海岸、Shorekeeper、Black Shores 相关角色会继续使用黑花图片；其他角色会根据角色名自动生成抽象流光徽记。聊天历史和发送等待提示也会用当前角色名，不再固定叫“黑海岸信标”。

已同步到 `release/QwenRoleBot` 的文件包括：`main.py`、`start_flow.bat`、`README.md`、`assets/README.md`、`src/qwen_rolebot/qt_ui.py`、`src/qwen_rolebot/theme.py`。

验证命令：

```powershell
.\.venv\Scripts\python.exe -m compileall src scripts main.py
.\.venv\Scripts\python.exe scripts\smoke_test.py
.\.venv\Scripts\python.exe -c "import sys; sys.path.insert(0,'.'); import main; print(main.choose_ui_mode(['--ui','flow'])); print(main.choose_ui_mode(['--ui','blackshore'])); print(main.choose_ui_mode(['--simple']))"
.\.venv\Scripts\python.exe -m compileall release\QwenRoleBot\src release\QwenRoleBot\main.py
```

验证结果：主目录编译通过，smoke test passed；`--ui flow` 和旧的 `--ui blackshore` 都会进入动态 UI，`--simple` 仍进入基础 UI；release 源码编译通过。

备注：尝试用 Qt offscreen 模式生成预览图时，离屏环境没有正确加载中文字体，截图中文字显示为方块。真实桌面窗口此前可以正常显示中文，所以未保留这张误导性的预览图。
