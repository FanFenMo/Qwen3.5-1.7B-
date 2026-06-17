# 移除背景右上角黑花执行记录

## 本次目标

用户反馈 UI 背景图右上角有一朵很丑的花。该图形来自动态背景层中的程序绘制黑花。由于真实黑花图片已经接入右侧状态面板，背景层不再需要重复绘制黑花。

## 执行方案

移除 `DynamicBackdrop.paintEvent` 中的背景黑花绘制调用，只保留右侧状态面板的真实黑花 PNG。修改后重新生成 UI 预览、同步 release，并运行编译与 smoke test。

## 实际执行记录

已修改：

- `src/qwen_rolebot/qt_ui.py`：移除 `DynamicBackdrop.paintEvent` 中的 `_paint_black_flower(painter)` 调用。背景右上角不再绘制程序生成黑花。

已生成新预览：

```text
docs/ui_blackshore_no_bg_flower.png
```

已执行验证：

```powershell
.\.venv\Scripts\python.exe -m compileall main.py src scripts
.\.venv\Scripts\python.exe .\scripts\smoke_test.py
.\scripts\package_release.ps1
.\.venv\Scripts\python.exe .\release\QwenRoleBot\scripts\smoke_test.py
```

结果均通过，release 已同步更新。
