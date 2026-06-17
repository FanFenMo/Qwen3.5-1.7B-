# 模型卡顿日志修正记录

## 本次目标

用户截图显示终端只出现 `libpng warning: iCCP: known incorrect sRGB profile`，没有出现预期的模型加载日志。需要修正诊断点位置，并清理 PNG 色彩配置警告，避免假日志干扰排查。

## 判断

截图中的 `libpng warning` 不是模型日志，而是 Qt 读取 PNG 图片时输出的色彩配置警告。之前新增的 `llm.load.start` 放在 `torch / peft / transformers` 导入之后，如果卡在导入阶段，就不会写出模型加载开始日志，因此诊断点不够靠前。

## 实施内容

把日志前移到聊天入口和模型导入之前。新增：

```text
llm.chat.start
llm.chat.real_model.start
llm.load.imports.start
llm.load.imports.done
```

同时保留原来的：

```text
llm.load.start / llm.load.done / llm.load.failed
llm.generate.start / llm.generate.done / llm.generate.failed
```

另外重写 PNG 资产，去掉异常 ICC/sRGB profile，减少终端里 `libpng warning` 对诊断日志的干扰。

## 实际执行记录

已把 `src/qwen_rolebot/llm_core.py` 的日志位置前移。现在只要进入聊天逻辑，就会先写：

```text
llm.chat.start
```

如果准备走真实本地模型，会继续写：

```text
llm.chat.real_model.start
llm.load.imports.start
llm.load.imports.done
llm.load.start
```

这样如果卡在导入 `torch / peft / transformers`，也能看到 `llm.load.imports.start`，不会像上一版那样完全没提示。

已在 PySide6 聊天入口增加：

```text
ui.chat.send
ui.chat.worker.start
ui.chat.worker.done
```

这能判断用户点击发送后，后台线程是否真的启动、是否正常返回。

已更新 `scripts/prepare_logo_assets.py`，生成高亮黑花后会重写黑花和背景 PNG 的元数据，去掉异常 ICC/sRGB profile。这样终端里应该不再被大量 `libpng warning` 刷屏。

已执行：

```powershell
.\.venv\Scripts\python.exe .\scripts\prepare_logo_assets.py
.\.venv\Scripts\python.exe -m compileall main.py src scripts
.\.venv\Scripts\python.exe .\scripts\smoke_test.py
.\scripts\package_release.ps1
```

验证结果：语法检查通过，smoke test 通过，release 已同步。另做了一次轻量日志测试，`logs/app.log` 已能写出：

```text
llm.chat.start chars=2 role=守岸人 history_items=0
llm.chat.fallback load_error=None
```

## 二次修正

用户截图显示已经出现 `ui.chat.send`，但没有出现 `ui.chat.worker.start`。这说明发送按钮事件已触发，但后台 `Worker` 没有真正开始执行。原因是 `run_worker()` 只保存了 `QThread` 引用，没有保存 `Worker` 对象引用；在 PySide 中，局部创建的 QObject 可能在启动前被 Python 回收。

已在 `QtRoleBotApp` 中新增 `self.active_workers`，并在 `run_worker()` 中保存 worker，线程结束后再清理。同时新增更细的线程日志：

```text
ui.worker.prepare
ui.worker.thread.started
ui.worker.thread.finished
```

修正后，如果点击发送，正常日志顺序应该至少出现：

```text
ui.chat.send
ui.worker.prepare
ui.worker.thread.started
ui.chat.worker.start
```

已执行验证：

```powershell
.\.venv\Scripts\python.exe -m compileall main.py src scripts
.\.venv\Scripts\python.exe .\scripts\smoke_test.py
```

并用 Qt 离屏方式模拟了一次发送“现在几点”。验证日志已经出现：

```text
ui.chat.send chars=4 role=守岸人
ui.worker.prepare name=_chat_task active_threads=0
ui.chat.worker.start chars=4 role=守岸人
llm.chat.start chars=4 role=守岸人 history_items=12
llm.chat.tool_request name=get_time
ui.chat.worker.done used_real_model=False reply_chars=71
ui.worker.thread.finished name=_chat_task
```

这说明后台聊天线程已经能正常启动并返回。已重新执行 `scripts/package_release.ps1`，release 同步完成。
