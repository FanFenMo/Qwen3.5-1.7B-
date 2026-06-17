# 模型加载崩溃修复计划

## 问题定位

用户问“你是谁”后程序崩溃。`logs/app.log` 显示第一次“你是谁”进入：

```text
llm.chat.real_model.start
llm.load.imports.start
```

随后用户又发起第二次“你是谁”，第二个后台线程也进入真实模型加载。两个线程在同一进程里同时到达：

```text
llm.load.start ... cuda=True
llm.load.start ... cuda=True
```

这意味着 Qwen3.5-4B 的 4bit 模型被并发加载两次，显存和底层 CUDA/量化库都可能被打爆，进程直接崩溃。

## 修复方案

在 `LocalLLM` 内部增加真实模型互斥锁。白名单工具请求仍然可以快速返回；只有需要真实模型的聊天会进入互斥区。若模型正在加载或生成，新的真实模型请求不再启动第二个加载线程，而是立即返回“模型正在加载/生成，请稍后再问”。

同时微调 UI worker 日志顺序，让 `ui.worker.thread.started` 更早出现，方便继续排查。

## 验证计划

先跑 `compileall` 和 `smoke_test.py`。再用脚本模拟两个并发真实模型请求，验证只有一个进入生成路径，另一个返回 busy 提示。最后同步 release。

## 实际执行记录

已在 `src/qwen_rolebot/llm_core.py` 中新增 `_real_model_lock`。白名单工具请求仍然可以直接返回；只有需要真实模型的请求会进入互斥锁。如果上一条真实模型请求还在加载或生成，新的真实模型请求会返回：

```text
本地 Qwen3.5 正在加载或生成上一条回复。先别连续发送，我会等星环校准完成；请稍后再问一次。
```

已调整 `src/qwen_rolebot/qt_ui.py` 的 worker 日志连接顺序，让 `ui.worker.thread.started` 在 worker 执行前写出，日志顺序更清楚。

已执行验证：

```powershell
.\.venv\Scripts\python.exe -m compileall main.py src scripts
.\.venv\Scripts\python.exe .\scripts\smoke_test.py
```

并发保护验证通过：模拟两个真实模型请求时，一个返回 `real-model-ok`，另一个返回 busy 提示，日志写出 `llm.chat.busy real_model_request_rejected`。

已用独立 Python 进程做一次真实模型短回复测试，避免 UI 崩溃影响判断。测试问题为“你是谁”，结果：

```text
used_real_model=True
llm.load.done seconds=14.04 adapter_loaded=False
llm.generate.done seconds=6.48 output_chars=76
```

这说明单次 Qwen3.5-4B 本地推理是可用的；之前崩溃的主要原因是并发加载两份真实模型。`adapter_loaded=False` 是因为正式目录 `outputs/shorekeeper_lora_adapter` 还没有完整训练产物，当前使用基础模型推理；烟测 adapter 在 `outputs/shorekeeper_lora_adapter_smoke`，没有被当成正式 adapter 加载。

已执行：

```powershell
.\scripts\package_release.ps1
```

release 已同步本次修复。
