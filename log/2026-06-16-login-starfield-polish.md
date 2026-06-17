# 登录页星点视觉修复记录

## 问题

上一版登录页顶部和背景里存在明显的横向线条，视觉上显得生硬，不符合想要的丝滑商业 AI 界面质感。

## 修复

1. 登录页顶部 `LoginSignalLines` 不再绘制波浪线和短横线，改为随机星点闪烁效果。
2. 动态背景去掉横向波纹和雾线，改为柔和暗色光晕加稀疏闪烁粒子。
3. 星点使用不同相位、半径和透明度，让它们随机出现、变亮、消失，避免固定装饰感。
4. 已同步修复到 `release/QwenRoleBot`。

## 验证

已运行：

```powershell
.\.venv\Scripts\python.exe -m compileall src main.py
.\.venv\Scripts\python.exe scripts\smoke_test.py
.\.venv\Scripts\python.exe -m compileall release\QwenRoleBot\src release\QwenRoleBot\main.py
```

结果：源码编译通过，`smoke test passed`，release 源码编译通过。另生成了离屏预览图，确认背景横线已移除，登录顶部组件只剩星点效果。
