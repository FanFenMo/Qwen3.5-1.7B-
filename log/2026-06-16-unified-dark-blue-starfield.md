# 暗蓝星空与统一星点闪烁记录

## 目标

统一登录页前景星点和主背景星点的闪烁速度、亮度和频率。星点完成一次闪烁后切换到新位置，不再在原位置反复闪。整体背景改为暗蓝色星空基调，星点颜色限定为白色、淡黄色和暗蓝色。

## 修复

1. 新增统一星点生成与闪烁逻辑：所有星点使用一致周期，只通过初始相位错开闪烁。
2. 星点每完成一个闪烁周期后重新随机位置、大小和颜色。
3. 登录页顶部星点和主背景星点共用同一套亮度曲线与配色。
4. 动态背景渐变改为暗蓝星空色调，移除绿色星点倾向。
5. 已同步修复到 `release/QwenRoleBot`。

## 验证

已运行：

```powershell
.\.venv\Scripts\python.exe -m compileall src main.py
.\.venv\Scripts\python.exe scripts\smoke_test.py
.\.venv\Scripts\python.exe -m compileall release\QwenRoleBot\src release\QwenRoleBot\main.py
```

结果：源码编译通过，`smoke test passed`，release 源码编译通过。另生成了离屏预览图 `outputs/login_darkblue_star_preview.png` 和 `outputs/login_darkblue_star_strip_preview.png` 观察星空效果。
