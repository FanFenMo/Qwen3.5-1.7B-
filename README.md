# 百答 - Qwen3-1.7B 本地角色工作台

基于千问小参数模型的本地部署、角色卡、QLoRA 微调和桌面聊天实验，主要围绕角色资料构建、模型优化和本机安全工具链展开。

这是一个面向《Python 程序设计》课程实践的本地 AI 项目。它的核心目标不是调用公有云 API，而是用 Python 完成本地聊天、角色卡管理、Qwen3-1.7B QLoRA 微调、SQLite 权限管理、桌面 GUI、日志记录和白名单电脑轻操作。

首次运行会自动创建管理员账户。登录界面不会展示默认账号密码；已经注册的账户会导出到 `docs/注册用户登记.md`，其中不包含密码和密码哈希。

## 快速运行

在 Windows 上进入项目目录后运行：

```powershell
.\start.bat
```

默认启动基础简洁 UI，默认角色是“本地助手”，适合课堂验收时先展示登录、聊天、数据库、日志和安全工具链路。

如果要展示 PySide6 动态流光主题，可以运行：

```powershell
.\start_flow.bat
```

旧的黑海岸启动脚本仍然保留，方便兼容之前的演示习惯：

```powershell
.\start_blackshore.bat
```

也可以手动指定：

```powershell
.\.venv\Scripts\python.exe .\main.py --ui flow
```

动态界面现在采用通用的“百答”工作台结构：深色玻璃面板、流动细线、星点和角色徽记都服务于当前选择的角色卡，不再只绑定黑海岸背景。守岸人角色仍保留在角色卡下拉框中，需要手动选择后使用；选择守岸人时，右侧会继续使用黑花徽记作为角色特例。

角色卡仍保留 `icon_path` 字段，但主界面不再为普通角色显示自动生成的 PNG 图标。守岸人使用黑花徽记，其他角色使用统一的动态线框徽记，避免出现难看的半截名称或不稳定图案。

如果要使用你提供的黑花原图，把图片保存为：

```text
assets/black_flower_logo.png
```

程序会从这张真实图片生成高可视版本：

```powershell
.\.venv\Scripts\python.exe .\scripts\prepare_logo_assets.py
```

Qt 界面会在守岸人/黑海岸相关角色下优先加载 `assets/black_flower_logo_lit.png`，让黑花在深色面板里更清楚；文件不存在时会退回原图，再退回内置绘制版。其他角色会显示由角色名生成的抽象流光徽记。

如果要给动态界面提供一张通用背景纹理，可以保存为：

```text
assets/flow_background.png
```

如果还想临时沿用你提供的第一张真实场景图，也可以把那张图保存为：

```text
assets/blackshore_background.png
```

程序会先使用通用流光背景；如果只存在旧的黑海岸背景图，也只会把它作为低透明纹理叠加，再绘制流动轨道和 UI 面板。

如果还没有 `.venv`，可以先创建环境并安装依赖：

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

真实 QLoRA 训练需要 CUDA 版 PyTorch。当前机器如果是 CPU 版 PyTorch，可以执行：

```powershell
.\scripts\install_cuda_deps.ps1
```

PyTorch 的 CUDA wheel 选择参考官方安装说明：[PyTorch previous versions](https://pytorch.org/get-started/previous-versions)。

## 微调流程

先下载基础模型：

```powershell
.\.venv\Scripts\python.exe .\scripts\download_model.py --kind base
```

然后运行 QLoRA：

```powershell
.\.venv\Scripts\python.exe .\scripts\generate_shorekeeper_dataset.py
.\.venv\Scripts\python.exe .\scripts\train_qlora.py --dataset datasets/shorekeeper_sft.jsonl --check-dataset
.\.venv\Scripts\python.exe .\scripts\train_qlora.py --base-model models/qwen3-1.7b --dataset datasets/shorekeeper_sft.jsonl --output outputs/shorekeeper_lora_adapter_qwen3_1_7b --preset fast
```

训练脚本支持 `smoke`、`fast`、`balanced`、`quality` 四个档位。8GB 显存机器优先用 `fast` 或 `balanced`，先确认效果再拉长步数。训练输出会写入 `outputs/shorekeeper_lora_adapter_qwen3_1_7b/`。GUI 推理时会优先加载 `models/qwen3-1.7b` 和对应 LoRA adapter；如果模型文件不存在，程序会进入演示推理模式，仍可展示 GUI、权限、数据库、日志和工具白名单。

守岸人资料摘要在 `data_sources/shorekeeper_profile.md`。生成脚本默认写出 `datasets/shorekeeper_sft.jsonl`（2000 条）和 `datasets/shorekeeper_sft_extended.jsonl`（4000 条），用于课程展示和后续完整训练。

如果要从网页抓取并清洗资料，生成 QLoRA 可读取的 JSONL，可以运行：

```powershell
.\.venv\Scripts\python.exe .\scripts\crawl_clean_to_jsonl.py --url-file .\config\crawler_sources_shorekeeper.txt --output .\datasets\shorekeeper_crawled_clean.jsonl --role-name 守岸人
```

也可以让脚本直接读取角色卡，先生成一份可检查的爬取计划：

```powershell
.\.venv\Scripts\python.exe .\scripts\crawl_clean_to_jsonl.py --role-card 守岸人 --requirement "整理守岸人的公开资料，生成适合 QLoRA 的事实摘要和原创问答素材。" --plan-only
```

软件界面里也有“资料采集”页面。你可以自己选择角色卡、填写数据需求和网页 URL，程序会生成计划并导出干净的 `.jsonl`，不需要每次都依赖开发者在命令行手动爬。

现在也支持“角色关键词研究”。输入角色关键词后，程序会自动寻找候选资料源，再复用现有清洗、审核、去重链路，生成角色卡草稿和更像角色本人说话的 QLoRA 训练集：

```powershell
.\.venv\Scripts\python.exe .\scripts\research_role_to_jsonl.py --keyword 守岸人 --requirement "整理角色身份、背景、性格和说话方式" --save-card
```

如果只想先看程序会找到哪些资料源，可以运行：

```powershell
.\.venv\Scripts\python.exe .\scripts\research_role_to_jsonl.py --keyword 守岸人 --discover-only
```

说明见 `docs/crawler_and_rolecard_optimization.md`。

角色卡现在支持 `skill_pack` 和 `model_preset`。为了照顾 8GB 显存，程序会限制每个角色真正进入模型的 prompt 总长度，守岸人默认仍保持短上下文和短输出，不会把整份角色资料原文塞进模型。角色卡页面可以手动编辑、检查、复制为新角色、导入导出 JSON，也可以直接套用“更快回复 / 平衡默认 / 角色表现更强”的推理模板。

## 速度优化与记忆

程序会保存完整聊天到 `data/app.db`。为了避免越聊越慢，模型不会每次读取全部历史，而是使用 SQLite 中的长期记忆摘要加最近 2 轮对话。

登录进入 PySide6 主界面后，程序会在后台预热 Qwen3-1.7B。右侧状态栏会显示“预热中 / 已就绪 / 加载失败”。默认采用快速档：生成上限为 96 tokens，回答更短，普通聊天会比原先 4B 模型更快、更省显存。

Qwen3-1.7B 当前默认使用 CUDA fp16 加载，并启用 PyTorch/SDPA 的矩阵运算优化；这比给 1.7B 默认套 4bit bitsandbytes 更适合课堂演示的预热速度。如果目标电脑显存不足，可以在启动前手动设置：

```powershell
$env:QWEN_ROLEBOT_QUANT="4bit"
.\start_blackshore.bat
```

如果模型正在加载或生成，你再次发送真实模型问题时会看到：

```text
我在处理...请等我一下
```

白名单工具请求，例如查看时间、写便签、列安全目录，不需要真实模型生成，通常会很快返回。

如果只是确认训练链路是否能跑通，可以先做 1-step 烟测，避免一开始就占用几个小时：

```powershell
.\.venv\Scripts\python.exe .\scripts\train_qlora.py --base-model models/qwen3-1.7b --dataset datasets/shorekeeper_sft.jsonl --output outputs/shorekeeper_lora_adapter_qwen3_1_7b_smoke --preset smoke --max-steps 1
```

## 白名单电脑操作

模型不会直接执行系统命令。它只会生成工具意图，真正执行由 Python 安全层完成。当前允许的工具包括：

- 查看当前时间。
- 写入 `data/notes/` 下的便签。
- 列出 `data`、`data/notes`、`docs` 这些安全目录。
- 打开 README 或课程报告文档。

删除文件、修改系统设置、运行任意 PowerShell、访问敏感目录都会被拒绝并记录到数据库。

## 可移植交付

生成 exe：

```powershell
.\scripts\build_exe.ps1
```

整理 release 目录：

```powershell
.\scripts\package_release.ps1
```

最终可把 `release/QwenRoleBot` 拷贝到其他 Windows 电脑。大模型文件体积较大，如果教学平台限制上传大小，可以按课程要求把模型放到网盘，把网盘链接写入 `大文件网盘链接.txt` 后随源码、报告和 PPT 一起提交。

## 验证

运行核心 smoke test：

```powershell
.\.venv\Scripts\python.exe .\scripts\smoke_test.py
```

通过后会看到 `smoke test passed`。程序启动时会自动清理聊天窗口里的演示测试消息，避免课堂展示时把测试文本显示出来。

## 参考

- Qwen3-1.7B 模型：[Qwen/Qwen3-1.7B](https://huggingface.co/Qwen/Qwen3-1.7B)
- 旧 Qwen3.5-4B 模型参考：[Qwen/Qwen3.5-4B](https://huggingface.co/Qwen/Qwen3.5-4B)
- GGUF 量化参考：[jc-builds/Qwen3.5-4B-Q4_K_M-GGUF](https://huggingface.co/jc-builds/Qwen3.5-4B-Q4_K_M-GGUF)

## 技术栈清单

课程验收可参考：

```text
docs/tech_stack_feature_checklist.md
```
