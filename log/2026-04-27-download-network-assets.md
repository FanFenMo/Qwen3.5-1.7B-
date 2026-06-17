# 联网下载执行计划

## 本次目标

把项目后续真实训练和可移植演示需要联网获取的资源下载到当前工作目录，包括 CUDA 版 PyTorch 依赖、项目 Python 依赖、Qwen3.5-4B 基础模型和便携推理参考用 GGUF 模型。

## 下载内容

- 使用 `scripts/install_cuda_deps.ps1` 安装或升级 CUDA 版 PyTorch、Transformers、PEFT、datasets、bitsandbytes、matplotlib、pyinstaller 等依赖。
- 使用 `scripts/download_model.py --kind base` 下载 `Qwen/Qwen3.5-4B` 到 `models/qwen3.5-4b`，用于 QLoRA 训练和 Python 推理。
- 使用 `scripts/download_model.py --kind gguf` 下载 `Qwen3.5-4B Q4_K_M GGUF` 到 `models/`，用于可移植包里的轻量推理备用资源。
- 下载完成后重新运行 smoke test，并重新整理 `release/QwenRoleBot`。

## 风险

模型文件体积较大，下载耗时取决于网络。若网络受限，需要提升权限联网执行。当前 `.venv` 原本是 CPU 版 PyTorch，安装 CUDA 版会占用更多磁盘空间，但这是进行真实 QLoRA 的必要条件。

## 实际执行记录

已先运行一次 `scripts/install_cuda_deps.ps1`，普通沙箱网络受限，pip 日志出现 `WinError 10013`。随后使用联网授权重新执行该脚本，已成功安装 CUDA 版 PyTorch 和项目依赖。

当前依赖状态：

- `torch 2.10.0+cu128`
- `cuda available True`
- GPU：`NVIDIA GeForce RTX 4060 Laptop GPU`
- 已安装/更新：`transformers 5.6.2`、`peft 0.19.1`、`huggingface_hub 1.12.0`、`matplotlib 3.10.9`、`pyinstaller 6.20.0`

已调整 `requirements.txt`，把 `torch`、`torchvision`、`torchaudio` 从普通依赖中移除，避免后续 `pip install -r requirements.txt` 把 CUDA 版 PyTorch 覆盖回非 CUDA 版本。CUDA 版 PyTorch 统一由 `scripts/install_cuda_deps.ps1` 安装。

模型下载状态：

- `Qwen/Qwen3.5-4B` 基础模型：已下载到 `models/qwen3.5-4b`。
- `Qwen3.5-4B Q4_K_M GGUF`：已下载到 `models/Qwen3.5-4B-Q4_K_M.gguf`。

## 继续执行记录

恢复执行后先确认 CUDA 与磁盘状态：

- `torch 2.10.0+cu128`
- `cuda available True`
- GPU：`NVIDIA GeForce RTX 4060 Laptop GPU`
- 下载前 E 盘剩余空间约 `103.08 GB`

已执行并完成：

- `.\.venv\Scripts\python.exe .\scripts\download_model.py --kind base`
- `.\.venv\Scripts\python.exe .\scripts\download_model.py --kind gguf`
- `.\.venv\Scripts\python.exe .\scripts\smoke_test.py`
- 真实本地推理探针：`used_real_model=True`，`load_error=None`
- `.\scripts\package_release.ps1`
- `.\.venv\Scripts\python.exe .\release\QwenRoleBot\scripts\smoke_test.py`

下载后模型目录大小约 `11.25 GB`。重新整理后的 `release/QwenRoleBot` 目录大小约 `11.25 GB`，已经包含模型文件。当前 E 盘剩余空间约 `80.57 GB`。

本次还修正了推理封装：调用 Qwen3.5 chat template 时加入 `enable_thinking=False`，并在系统提示中要求不输出思考草稿。真实推理探针已返回正常中文角色回答。
