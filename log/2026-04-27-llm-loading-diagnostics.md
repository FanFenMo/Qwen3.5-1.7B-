# 本地模型卡顿诊断日志计划

## 本次目标

用户反馈启动后模型好几分钟不回复，需要加最少量的运行日志，判断到底卡在模型加载、LoRA adapter 加载，还是已经进入生成回复阶段。

## 实施内容

在 `src/qwen_rolebot/llm_core.py` 中增加两个核心检查点日志：

```text
llm.load.start / llm.load.done / llm.load.failed
llm.generate.start / llm.generate.done / llm.generate.failed
```

日志会写入 `logs/app.log`，复用现有 `qwen_rolebot` logger。模型加载日志会记录模型路径、LoRA 路径、CUDA 是否可用和设备名；生成日志会记录 prompt 长度、最大生成 token 数、耗时和输出长度。

## 验证计划

运行语法检查和 `scripts/smoke_test.py`，确认不会影响白名单工具、危险操作拒绝和演示模式。由于 smoke test 默认命中工具和危险请求，不会强行加载大模型；真实卡顿时可直接看 `logs/app.log`。

## 实际执行记录

已在 `LocalLLM._load_model()` 增加模型加载检查点。启动真实模型推理时，`logs/app.log` 会出现类似：

```text
llm.load.start model_dir=... adapter_dir=... cuda=True device=NVIDIA GeForce RTX 4060 Laptop
llm.load.done seconds=... adapter_loaded=True/False
```

如果模型加载失败，会写入：

```text
llm.load.failed seconds=...
```

已在 `LocalLLM._generate_with_model()` 增加生成检查点。模型加载完成并准备生成回复时，`logs/app.log` 会出现：

```text
llm.generate.start prompt_chars=... history_items=... max_new_tokens=...
llm.generate.done seconds=... output_chars=...
```

如果加载失败导致无法生成，会写入 `llm.generate.skip load_error=...`；如果生成阶段异常，会写入 `llm.generate.failed seconds=...`。

已执行验证：

```powershell
.\.venv\Scripts\python.exe -m compileall main.py src scripts
.\.venv\Scripts\python.exe .\scripts\smoke_test.py
.\scripts\package_release.ps1
```

验证结果：语法检查通过，smoke test 通过，`release/QwenRoleBot` 已同步本次日志代码。
