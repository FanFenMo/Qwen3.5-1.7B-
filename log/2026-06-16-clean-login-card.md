# 登录卡片文案与质感优化记录

## 目标

去掉登录页中“本地角色工作台”“登录后进入本地 AI 角色工作台”等说明性文字，保留闪烁星空和“百答”品牌名，同时让登录卡片更精致。

## 修复

1. 登录卡片只保留星空顶部、标题、用户名、密码、登录和注册按钮。
2. 登录卡片宽度从 500 收窄到 462，减少空旷感。
3. 输入框和按钮统一高度，重新调整间距，让布局更紧凑。
4. 登录卡片增加淡入后的阴影效果，避免淡入动画覆盖阴影。
5. 注册按钮改为更低调的次级按钮样式。
6. 已同步修复到 `release/QwenRoleBot`。

## 验证

已运行：

```powershell
.\.venv\Scripts\python.exe -m compileall src main.py
.\.venv\Scripts\python.exe scripts\smoke_test.py
.\.venv\Scripts\python.exe -m compileall release\QwenRoleBot\src release\QwenRoleBot\main.py
```

结果：源码编译通过，`smoke test passed`，release 源码编译通过。已确认源码和 release 中不再包含“本地角色工作台”“登录后进入”文案。
