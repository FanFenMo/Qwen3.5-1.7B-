# 课程实践报告草稿

## 选题说明

本项目选题为“基于 Qwen3.5 微调的本地角色扮演聊天 Bot”。系统使用 Python 完成本地 GUI、用户权限、数据库、网络模型下载、QLoRA 微调、推理封装、日志记录和白名单电脑操作。项目不把公有云 LLM API 作为核心能力，核心聊天能力来自本地开源模型和 LoRA 适配器。

## 技术栈

界面使用 Tkinter。数据库使用 SQLite。模型训练使用 Transformers、PEFT、bitsandbytes、datasets 和 accelerate。网络功能使用 requests 与 huggingface_hub。日志使用 Python logging 和 SQLite 应用日志表。打包使用 PyInstaller。

## 模块设计

`main.py` 是程序入口。`src/qwen_rolebot/ui.py` 负责备用 GUI，`qt_ui.py` 负责 PySide6 动态 GUI。`auth.py` 负责登录、注册和改密码。`db.py` 封装 SQLite 表结构与 CRUD。`llm_core.py` 封装本地模型推理、演示模式和工具意图识别。`training.py` 提供 Qwen3-1.7B QLoRA 微调流程。`tool_executor.py` 负责白名单电脑操作。`model_downloader.py` 负责模型下载。

## 基础功能对应

项目提供 PySide6 动态图形界面，并保留 Tkinter 备用界面，支持登录、注册、聊天、角色卡编辑、训练入口和管理员日志查看。用户身份与权限由 SQLite 保存，管理员可以查看用户和日志，普通用户只能使用聊天与角色卡功能。数据库中保存用户、角色卡、聊天记录、工具调用、训练任务和日志。AI 核心功能为 Qwen3-1.7B QLoRA 微调和本地推理。网络功能体现在 Hugging Face 模型下载和连接检测。

## 进阶功能对应

项目实现了日志与异常监控、AI 模型轻量化微调、训练数据 JSONL 构建、可移植打包脚本和工具调用安全控制。后续可以在训练完成后增加 loss 曲线可视化截图，用于 PPT 展示。

## 运行步骤

先运行 `start.bat` 打开 GUI。默认管理员账号为 `admin`，密码为 `admin123456`。真实训练前执行 `scripts/install_cuda_deps.ps1` 安装 CUDA 版 PyTorch，再执行 `scripts/download_model.py --kind base` 下载模型，最后执行 `scripts/train_qlora.py` 训练 LoRA adapter。

## 安全策略

模型不会直接控制电脑。模型输出的电脑操作意图必须经过 `ToolExecutor` 的白名单校验。允许操作包括查看时间、写便签、列安全目录和打开项目文档。危险操作会被拒绝，并写入 SQLite 的工具调用记录和应用日志。

## 可移植说明

项目所有路径都通过相对路径计算，不写死开发机盘符。`scripts/package_release.ps1` 会整理 `release/QwenRoleBot`，其中包含源码、配置、数据集、文档、脚本、模型目录和输出目录。目标电脑只需要 Windows 和对应 Python 环境；如果使用 PyInstaller 打包，则可直接运行 exe。
