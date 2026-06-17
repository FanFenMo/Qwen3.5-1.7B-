# 登录卡片星点节奏放缓记录

## 问题

登录页中间卡片顶部的星点闪烁过快，视觉上容易显得躁动。

## 修复

1. 将统一星点闪烁周期从约 2.5 秒一轮放慢到约 5 秒以上一轮。
2. 降低登录卡片顶部星点数量，从 58 个降到 34 个。
3. 压低星点峰值亮度，并让亮起和消失曲线更柔和。
4. 已同步修复到 `release/QwenRoleBot`。

## 验证

已运行：

```powershell
.\.venv\Scripts\python.exe -m compileall src main.py
.\.venv\Scripts\python.exe scripts\smoke_test.py
.\.venv\Scripts\python.exe -m compileall release\QwenRoleBot\src release\QwenRoleBot\main.py
```

结果：源码编译通过，`smoke test passed`，release 源码编译通过。另生成了 `outputs/login_slow_star_strip_preview.png` 观察中间星点密度。
