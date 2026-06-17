# 2026-05-26 黑海岸守岸人回复慢排查与优化记录

## 目标

用户通过黑海岸启动脚本进入守岸人版本后，发现发送消息后长时间没有回复。随后第一条消息最终回复出来，说明程序大概率没有完全崩溃，但需要判断是首次模型加载/矩阵运算慢，还是 UI 线程、工作线程、模型锁或日志显示存在 bug。

本次目标是：

1. 读取运行日志，判断卡在模型加载、prompt 构造、generate，还是 UI 工作线程。
2. 如果发现 bug，直接修复。
3. 增加更清楚的阶段日志和 UI 状态，避免用户以为程序卡死。
4. 在 Python 技术栈内优化推理速度，优先从上下文长度、采样参数、dtype、attention 实现、CUDA 矩阵设置和推理模式入手。

## 初步判断

第一条消息最终回复出来，说明发送链路和模型推理链路至少能跑通。当前更可能是性能问题：首次加载模型、CUDA 初始化、transformers 生成阶段耗时较高。

## 执行结果

已完成。

## 日志判断

这次不是“消息完全没进入推理”的死 bug。日志显示黑海岸 UI 的发送链路能进入 `_chat_task`，也能进入 `LocalLLM.chat()` 和 `llm.generate.start`。真正慢的是首次预热加载。

关键日志：

- 旧黑海岸预热：`llm.load.imports.done seconds=101.14`，`llm.load.done seconds=149.77`。
- 预热完成后生成：常见为 4-10 秒，最长一次约 25 秒。

所以主要问题是首次模型加载太慢，不是生成阶段完全不可用。

## 已修复/优化

1. 黑海岸 UI 现在会在登录页就开始后台预热，而不是登录进入主界面后才开始。这样用户输入账号密码、进入界面的时间可以和模型加载重叠。
2. 如果用户在预热没结束时发送消息，聊天线程会等待预热锁释放后继续生成，不再只立刻返回“我在处理...请等我一下”。
3. 黑海岸 UI 的阶段提示改成更明确的“等待预热...”和“生成中...”，避免看起来像程序卡死。
4. Qwen3-1.7B 默认加载路径改为 CUDA fp16 + SDPA attention，不再默认套 4bit bitsandbytes。
5. 如果没有 LoRA adapter，不再提前导入 PEFT，减少首次依赖导入时间。
6. 启用 PyTorch CUDA 矩阵设置：`allow_tf32` 和 `set_float32_matmul_precision("high")`。
7. 默认输出上限从 128 调到 96，最近上下文从 4 条调到 3 条，降低生成阶段的额外开销。

## 验证

- `python -m compileall main.py src scripts` 通过。
- `scripts/smoke_test.py` 通过。
- `release/QwenRoleBot/scripts/smoke_test.py` 通过。
- 单独 Python 进程真实预热测试通过：`ok=True`，预热耗时约 9-10 秒。
- 最新日志显示新加载路径为 `quant_mode=fp16`。

## 使用说明

这次改动需要重启程序才生效。关闭当前黑海岸窗口后重新运行：

```powershell
.\start_blackshore.bat
```

如果某台电脑显存不足，可以手动切回 4bit：

```powershell
$env:QWEN_ROLEBOT_QUANT="4bit"
.\start_blackshore.bat
```
