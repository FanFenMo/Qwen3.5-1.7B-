# 暂停与恢复记录

## 当前暂停原因

电脑电量不足，先暂停联网下载和后续训练准备。当前项目代码和依赖环境已经保存到磁盘。

## 已完成

- 已实现课程项目主体代码：Tkinter GUI、登录注册、权限管理、SQLite 数据库、角色卡、白名单电脑操作、日志、Qwen3.5 QLoRA 训练封装、本地推理封装、演示模式。
- 已生成可移植目录：`release/QwenRoleBot`。
- 已写入主要实施计划：`log/2026-04-27-qwen35-rolebot-implementation-plan.md`。
- 已写入联网下载计划和执行记录：`log/2026-04-27-download-network-assets.md`。
- 已安装 CUDA 版 PyTorch 和项目依赖。

## 当前环境状态

- Python 环境：`.venv`
- PyTorch：`torch 2.10.0+cu128`
- CUDA 可用：`True`
- GPU：`NVIDIA GeForce RTX 4060 Laptop GPU`
- 已安装关键依赖：`transformers 5.6.2`、`peft 0.19.1`、`huggingface_hub 1.12.0`、`matplotlib 3.10.9`、`pyinstaller 6.20.0`

## 尚未完成

- 尚未下载 `Qwen/Qwen3.5-4B` 基础模型。
- 尚未下载 `Qwen3.5-4B Q4_K_M GGUF` 便携模型。
- 尚未运行真实 QLoRA 训练。
- 尚未在下载模型后重新打包 release。

## 恢复后建议执行

先确认 CUDA 仍可用：

```powershell
.\.venv\Scripts\python.exe -c "import torch; print(torch.__version__); print(torch.cuda.is_available()); print(torch.cuda.get_device_name(0) if torch.cuda.is_available() else 'CPU only')"
```

然后下载基础模型：

```powershell
.\.venv\Scripts\python.exe .\scripts\download_model.py --kind base
```

再下载 GGUF 便携模型：

```powershell
.\.venv\Scripts\python.exe .\scripts\download_model.py --kind gguf
```

最后重新验证和整理 release：

```powershell
.\.venv\Scripts\python.exe .\scripts\smoke_test.py
.\scripts\package_release.ps1
.\.venv\Scripts\python.exe .\release\QwenRoleBot\scripts\smoke_test.py
```

## 重要提醒

模型下载需要联网授权。上一次尝试下载 `Qwen/Qwen3.5-4B` 时，联网授权被拒绝，所以模型文件还没有落到 `models/` 目录。恢复后需要允许该联网下载步骤。
