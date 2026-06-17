# Qwen3.5 角色聊天 Bot 实施计划

## 本次目标

在 `E:\QWEN_demo` 中实现一个 Windows 可移植的本地角色扮演聊天 Bot 项目。项目需要体现课程要求中的 Python GUI、用户权限、网络功能、SQLite 数据库、AI 核心能力、日志和异常监控，同时突出“本地模型微调”这一核心亮点。

## 已确认方案

项目采用 Python 技术栈。开发机上使用 `Qwen/Qwen3.5-4B` 进行 QLoRA 微调，训练输出 LoRA adapter、训练日志和训练前后对比样例。交付给其他电脑时不要求重新训练，而是携带推理所需模型文件、GUI 程序、数据库模板、配置文件和启动脚本，形成 Windows 拷贝即用目录。

用户界面使用 Tkinter。账号、角色卡、聊天记录、训练任务和工具调用记录存入 SQLite。普通用户可以聊天、编辑角色卡、触发允许范围内的电脑轻操作；管理员可以查看用户、日志和训练任务。

电脑操作只开放白名单能力：查看时间、写本地便签、列出安全目录、打开 README 或白名单内的路径。模型只生成工具意图，真正执行前由 Python 安全层校验。删除文件、修改系统设置、运行任意命令、访问敏感目录等危险操作全部拒绝并写入日志。

## 本次会创建的主要内容

- `src/qwen_rolebot/`：核心 Python 包，包括路径管理、数据库、权限、日志、角色卡、工具执行、LLM 推理和训练封装。
- `main.py`：Tkinter GUI 入口。
- `scripts/`：依赖安装、模型下载、QLoRA 训练、打包 release 的辅助脚本。
- `config/`：默认角色卡和工具白名单配置。
- `datasets/`：演示级角色扮演和工具调用训练数据。
- `README.md` 和 `docs/`：运行说明、课程验收说明和可移植交付说明。
- `start.bat`：Windows 一键启动脚本。

## 执行策略

先保证项目在没有大模型文件时也能打开 GUI、完成登录、数据库、角色卡、工具白名单和日志演示。随后提供真实 QLoRA 训练脚本和推理加载逻辑：当模型和 LoRA adapter 存在时使用真实本地模型；文件缺失时使用内置演示回复，便于课堂先展示工程闭环。

## 风险与处理

Qwen3.5-4B 模型体积较大，下载和训练依赖网络、磁盘空间和 CUDA 版 PyTorch。当前 `.venv` 中 PyTorch 是 CPU 版，因此真实 QLoRA 前需要安装 CUDA 版依赖。执行过程中若网络或权限受限，会保留脚本和说明，不把未下载的大文件写死进项目。

## 验收检查

完成后运行基础 smoke test，确认数据库初始化、默认管理员、角色卡加载、白名单工具执行、危险操作拒绝和核心模块导入正常。GUI 可通过 `start.bat` 或 `python main.py` 启动。可移植 release 通过脚本生成，模型文件放在 `release/models/`，大文件可按课程要求改用网盘链接提交。

## 实际执行记录

本次已创建项目基础结构、核心 Python 包、配置文件、演示数据集、GUI 入口、训练脚本、模型下载脚本、CUDA 依赖脚本、PyInstaller 打包脚本、release 整理脚本、README 和课程报告草稿。

已完成的关键文件包括：

- `main.py`
- `src/qwen_rolebot/`
- `config/role_cards.json`
- `config/tool_whitelist.json`
- `datasets/roleplay_tool_sft.jsonl`
- `scripts/install_cuda_deps.ps1`
- `scripts/download_model.py`
- `scripts/train_qlora.py`
- `scripts/smoke_test.py`
- `scripts/build_exe.ps1`
- `scripts/package_release.ps1`
- `README.md`
- `docs/course_project_report.md`
- `docs/portable_release.md`

已执行检查：

- `.\.venv\Scripts\python.exe -m compileall main.py src scripts`：通过。
- `.\.venv\Scripts\python.exe .\scripts\smoke_test.py`：通过。
- `.\scripts\package_release.ps1`：通过，生成 `release/QwenRoleBot`。
- `.\.venv\Scripts\python.exe .\release\QwenRoleBot\scripts\smoke_test.py`：通过。
- `rg -n "TODO|TBD|pass$|NotImplemented" ...`：未发现遗留占位项。

当前限制：

当前 `.venv` 中 PyTorch 是 CPU 版，检查结果为 `torch=2.11.0+cpu`、`cuda=False`。因此真实 QLoRA 训练前需要执行 `scripts/install_cuda_deps.ps1` 安装 CUDA 版 PyTorch，并下载 `Qwen/Qwen3.5-4B` 模型。由于模型体积较大，本次实现先完成工程闭环、脚本和演示模式，没有直接下载大模型文件。
