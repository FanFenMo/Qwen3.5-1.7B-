# Python 技术栈实现功能清单

本项目除本地大模型权重外，主要功能均由 Python 技术栈实现。

## 桌面 GUI

- `Tkinter` 实现默认基础桌面 UI，包含登录页、聊天页、角色卡页、网络爬虫页、微调训练页和管理员日志页。
- `PySide6` 实现可选黑海岸动态 UI，用于展示深色主题、动态背景、角色卡、网络爬虫和日志视图。
- `QPainter` / `QTimer` 实现可选动态背景、星环、潮汐线、信标动效和黑花展示。
- `QThread` 在可选 PySide6 UI 中实现模型预热、聊天推理和训练任务后台运行，避免主界面卡死。

## 本地数据与权限

- `sqlite3` 实现用户账号、角色卡、聊天记录、工具调用、训练记录、运行日志和长期记忆摘要保存。
- `hashlib` / `secrets` 实现本地账号密码哈希和默认管理员登录。
- `pathlib` 实现可移植相对路径，避免写死开发机路径。
- Python 白名单安全层负责工具校验，拒绝删除文件、任意命令、系统设置修改和敏感目录访问。

## 本地模型与微调

- `transformers` 加载本地 Qwen3-1.7B 模型并执行聊天推理。
- `torch` + CUDA 实现 GPU 推理和训练加速。
- 默认推理使用 CUDA fp16、SDPA attention 和 PyTorch TF32 矩阵设置，减少 Qwen3-1.7B 预热加载时间。
- `bitsandbytes` 实现 4bit 量化加载，降低显存占用。
- `peft` 实现 LoRA / QLoRA adapter 训练与加载。
- `datasets` 读取 JSONL SFT 数据集。

## 角色卡、数据集与记忆

- 默认角色卡为“本地助手”，适合课程验收和通用本地聊天。
- “守岸人”作为可选角色保留，可用于展示角色扮演和风格化微调方向。
- 角色卡新增 `skill_pack` 和 `model_preset`，让不同角色拥有不同专长包和推理参数。
- 守岸人第一版专长包覆盖黑海岸边界、Tethys 设定表达、本地部署协助、QLoRA 数据清洗和安全工具策略。
- Python 脚本生成守岸人 SFT 数据集：`datasets/shorekeeper_sft.jsonl` 和扩展集。
- `scripts/crawl_clean_to_jsonl.py` 实现网页抓取、正文抽取、清洗、审核、去重和 QLoRA JSONL 导出。
- GUI 网络爬虫页可以按角色卡生成爬取计划，并由用户自己填写 URL 后导出训练 JSONL，不再只依赖开发者手动爬取。
- `scripts/research_role_to_jsonl.py` 支持输入角色关键词，自动寻找候选资料源，生成角色卡草稿和角色化 QLoRA 训练集。
- `role_dataset_builder.py` 把干净资料转成身份问答、设定问答、语气示范、安全拒绝、工具调用等更适合角色微调的样本。
- `MemoryService` 把完整聊天压缩为长期记忆摘要，模型每次只读取摘要和最近少量对话，避免越聊越慢。
- SQLite 完整保存聊天历史，摘要只用于加速和保持上下文。

## 可移植交付

- `start.bat` 一键启动 Python 程序。
- `start_blackshore.bat` 一键启动可选黑海岸动态 UI。
- `scripts/download_model.py` 下载 Qwen3-1.7B 本地模型。
- `scripts/train_qlora.py` 启动 QLoRA 微调。
- `scripts/package_release.ps1` 整理可移植 release 目录。
- `scripts/smoke_test.py` 验证登录、角色卡、白名单工具、危险操作拒绝和数据库写入。

## 日志与排查

- Python `logging` + `RotatingFileHandler` 写入 `logs/app.log`。
- SQLite `app_logs` 保存应用事件。
- `log/*.md` 记录每次正式执行计划、命令、结果和风险。
- 模型加载日志记录 `llm.load.*`、生成日志记录 `llm.generate.*`，方便判断卡在加载还是推理。
