# 角色图标 120fps 与差异化设计执行记录

## 目标

这次改两件事：右上角角色图标动画帧率提升到接近 120fps；不同角色卡生成的图标不能只是换颜色，要在构图、元素、线条和符号结构上明显不同。

同时加入“本地模型设计辅助”能力：不使用云端图像生成，而是让本地文本模型在可用时生成一个简短的图标设计 JSON，再由 Python/Pillow 按这个设计绘制 PNG。为了避免拖慢启动，默认启动和自动补图标仍走快速规则算法；只有需要强制重新生成图标时才适合启用本地模型辅助。

## 执行计划

1. 检查 `RoleSigil` 动画计时器和 `role_icons.py` 图标生成逻辑。
2. 将 `RoleSigil` 定时器从约 25fps 提升到约 120fps，并缩小单帧变化量，避免抖动。
3. 重写角色图标绘制逻辑，增加多种构图家族：星核、晶体、轨道、盾徽、波纹、棱镜、终端节点等。
4. 增加本地模型设计辅助函数，生成受控 JSON 设计方案；解析失败时回退到规则算法。
5. 增加脚本入口，方便之后对某个角色强制重新生成更有特色的图标。
6. 重新生成现有非黑花角色图标，编译、smoke test，并同步 release。

## 结果

已完成。

右上角角色图标动画已从原来的 `40ms` 定时器调整为 `8ms` 精确定时器，目标接近 120fps。动画只重绘 `RoleSigil` 小组件，不会主动重绘整页。

`role_icons.py` 已重写为“先设计、再绘制”的结构。普通规则算法不再只换颜色，而是会根据角色卡内容选择不同构图家族：`star_core`、`crystal`、`orbit`、`shield`、`ripple`、`prism`、`terminal`。例如本地助手会更偏终端面板，守护/安全类会偏盾徽，星海/信标类会偏轨道核心。

新增本地模型设计辅助：`ensure_role_icon(..., use_local_model=True)` 会尝试调用本地 Qwen 文本模型生成图标设计 JSON，再由 Pillow 画成 PNG。解析失败或模型不可用时会自动回退到规则算法。为了不拖慢启动，默认自动补图标和新建角色卡仍使用快速规则算法；需要更定制时再手动触发。

角色卡页面新增两个按钮：`重生成图标` 和 `本地模型设计图标`。前者快速重画，后者会在后台调用本地模型设计后重画。

新增脚本：

```powershell
.\.venv\Scripts\python.exe .\scripts\regenerate_role_icons.py --all
.\.venv\Scripts\python.exe .\scripts\regenerate_role_icons.py --role 爱弥斯 --use-local-model
```

已用新算法重新生成非黑花角色图标：`本地助手.png`、`璃月.png`、`爱弥斯.png`。守岸人继续使用黑花图。

已同步到 `release/QwenRoleBot`：`qt_ui.py`、`role_icons.py`、`scripts/regenerate_role_icons.py`、`README.md` 和 `assets/role_icons/`。

验证命令：

```powershell
.\.venv\Scripts\python.exe -m compileall src scripts main.py
.\.venv\Scripts\python.exe scripts\smoke_test.py
.\.venv\Scripts\python.exe scripts\regenerate_role_icons.py --role 爱弥斯
.\.venv\Scripts\python.exe -m compileall release\QwenRoleBot\src release\QwenRoleBot\scripts
```

验证结果：主目录编译通过，`smoke test passed`；爱弥斯图标可快速重生成；release 源码和脚本编译通过，release 图标资源与主目录一致。`--use-local-model` 入口已实现但本次未实际运行，因为它会加载本地大模型，耗时取决于当前机器状态。
