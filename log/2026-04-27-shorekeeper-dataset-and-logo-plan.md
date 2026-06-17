# 守岸人数据集与黑花可视性优化执行计划

## 本次目标

根据用户确认的计划，完成两项工作：一是把右侧黑花徽记调亮，提高它在深色 UI 中的可视性；二是整理守岸人公开资料，生成尽可能多但可控、可训练的中文 SFT 数据集，并把默认角色卡切换为守岸人。

## 实施内容

先基于 `assets/black_flower_logo.png` 生成高可视版本 `assets/black_flower_logo_lit.png`。新图保留透明背景和原始轮廓，把黑色图形转为冷白/浅青高亮，并在 UI 中优先加载高亮版；原始黑花继续保留。

再建立 `data_sources/shorekeeper_profile.md`，整理守岸人的事实卡、口吻卡、边界卡和资料来源。训练集不直接复制官方长文本或语音台词，而是根据公开资料摘要和原创模板生成角色扮演问答。

新增 `scripts/generate_shorekeeper_dataset.py`，生成 `datasets/shorekeeper_sft.jsonl`（2000 条）和 `datasets/shorekeeper_sft_extended.jsonl`（4000 条），并提供格式校验。样本覆盖守岸人自我介绍、黑海岸、Tethys System、守护职责、羁绊、安抚、电脑白名单工具调用、危险操作拒绝、课程项目说明和 QLoRA 故障排查。

最后更新默认角色卡与训练入口，使 UI 默认角色更贴近守岸人，训练页默认使用 `datasets/shorekeeper_sft.jsonl` 和 `outputs/shorekeeper_lora_adapter`。

## 验证计划

验证高亮黑花资产是否为 RGBA、透明背景是否保留。验证两个 JSONL 数据集行数、结构和重复率。运行 `compileall`、`smoke_test.py`、Qt 离屏启动并导出新 UI 预览。重新整理 release 并运行 release smoke test。

## 实际执行记录

已新增 `assets/black_flower_logo_lit.png`，由 `scripts/prepare_logo_assets.py` 从用户提供的 `assets/black_flower_logo.png` 生成。图片为 RGBA，alpha 范围为 `(0, 255)`，左上角透明像素保留；PySide6 UI 已优先加载高亮版，找不到时再回退原图。

已联网参考并整理守岸人资料，资料摘要写入 `data_sources/shorekeeper_profile.md`。使用来源包括 Wuthering Waves Wiki 英文守岸人条目、鸣潮 Wiki 中文守岸人条目、Black Shores 条目、Wuthering.gg 守岸人信息页和库洛官方二创指南。训练集只使用事实摘要和原创模板，不复制官方长段语音或剧情文本。

已新增 `scripts/generate_shorekeeper_dataset.py`，生成结果如下：

```text
datasets/shorekeeper_sft.jsonl          2000 条
datasets/shorekeeper_sft_extended.jsonl 4000 条
可用候选样本                         4788 条
```

第一次生成器只得到 2352 条，数量不够；随后扩展模板池，把项目答辩、训练故障、守岸人口吻、黑海岸意象、白名单工具和危险请求拒绝做交叉组合，第二次生成达到目标。

已更新默认角色卡：`守岸人` 排在第一位，`璃月` 保留。训练入口默认改为本地模型 `models/qwen3.5-4b`、数据集 `datasets/shorekeeper_sft.jsonl`、正式输出 `outputs/shorekeeper_lora_adapter`。推理侧默认 LoRA 目录同步改为 `outputs/shorekeeper_lora_adapter`。

已运行 1-step QLoRA 烟测，输出到 `outputs/shorekeeper_lora_adapter_smoke`，不冒充正式成品。烟测结果：`global_step=1`，`train_loss=4.3067307472229`，说明本地模型、CUDA、4bit QLoRA、数据集和 LoRA adapter 保存链路可用。完整训练预计明显更久，正式命令仍写在 README 中。

已导出 UI 预览图：`docs/ui_blackshore_lit_logo.png`。截图使用真实 Windows Qt 窗口捕获，中文字体正常，右侧黑花信标比原先更亮。

已重新整理 `release/QwenRoleBot`。release 中确认存在：

```text
assets/black_flower_logo_lit.png
data_sources/shorekeeper_profile.md
datasets/shorekeeper_sft.jsonl
datasets/shorekeeper_sft_extended.jsonl
config/role_cards.json
```

## 已执行命令

```powershell
.\.venv\Scripts\python.exe .\scripts\prepare_logo_assets.py
.\.venv\Scripts\python.exe .\scripts\generate_shorekeeper_dataset.py
.\.venv\Scripts\python.exe -m compileall main.py src scripts
.\.venv\Scripts\python.exe .\scripts\smoke_test.py
.\.venv\Scripts\python.exe .\scripts\train_qlora.py --base-model models/qwen3.5-4b --dataset datasets/shorekeeper_sft.jsonl --output outputs/shorekeeper_lora_adapter_smoke --max-steps 1
.\scripts\package_release.ps1
.\.venv\Scripts\python.exe .\release\QwenRoleBot\scripts\smoke_test.py
```

## 验证结果

`compileall` 通过。主项目 `smoke_test.py` 通过。release 版 `smoke_test.py` 通过。守岸人主数据集行数为 2000，扩展数据集行数为 4000，JSONL 首行 roles 为 `system/user/assistant`。当前数据库角色卡排序验证为 `['守岸人', '璃月']`。

## 后续建议

如果要正式训练守岸人 LoRA，运行：

```powershell
.\.venv\Scripts\python.exe .\scripts\train_qlora.py --base-model models/qwen3.5-4b --dataset datasets/shorekeeper_sft.jsonl --output outputs/shorekeeper_lora_adapter --epochs 1
```

如果只想继续做短测试，可以把 `--max-steps` 设置为 10、50 或 200；正式展示前建议至少保留一次完整训练日志和 10 个固定问题的训练前后对比。
