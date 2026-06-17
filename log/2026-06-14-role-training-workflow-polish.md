# 角色卡与训练模块继续优化记录

## 目标

这次继续完善本地角色卡模块和 QLoRA 训练模块，重点不是重写项目，而是在已有结构上把“可用性”和“速度控制”补齐。目标是让用户能更方便地编辑角色卡、复制角色、导入导出角色卡，并且在训练前先检查 JSONL 数据质量；训练时可以选择适合 8GB 显存的档位，减少误操作和无效等待。

## 当前观察

项目已经有比较清楚的结构：`role_cards.py` 管角色卡持久化和默认角色，`training.py` 管 QLoRA 训练，`qt_ui.py` 管 PySide6 界面，`role_research.py` 负责关键词资料研究和角色数据集生成。当前训练页只暴露了基础模型、训练数据和输出目录，缺少训练档位、数据集检查和关键训练参数。角色卡页能手动编辑字段，但缺少复制角色、导入导出 JSON、保存前检查等更顺手的功能。

## 执行计划

先在 `training.py` 中增加训练预设和数据集检查函数。预设分为试跑、快速、均衡、质量优先几档，默认偏向 8GB 显存友好；数据集检查会统计记录数、坏行、空消息、平均长度、角色消息分布，让用户在开训前知道 JSONL 是否靠谱。

然后在 `qt_ui.py` 的训练页加入训练档位和参数输入，把 `max_steps`、`max_seq_length`、学习率、梯度累积、LoRA rank 等常用参数暴露出来，并加一个“检查训练集”按钮。训练开始时会把这些参数写入 `FineTuneConfig`，训练完成后仍按原逻辑把 adapter 绑定到当前角色卡。

角色卡页会补上“检查角色卡”“复制为新角色”“导出 JSON”“导入 JSON”几个操作。复制角色会清空 adapter 路径并重新生成图标，避免新角色误绑定旧角色微调文件。导入导出放在 `config/exported_role_cards/`，方便以后迁移和备份。

最后运行 `compileall` 和 `smoke_test.py`，再把改动同步到 `release/QwenRoleBot`，保证可拷贝版本也能用。

## 风险

本次不会真正启动长时间 QLoRA 训练，只做配置和入口验证。训练速度的提升主要来自更短序列、更少步数、较小 LoRA rank 和更明确的训练档位；真正训练耗时仍取决于显卡、数据集大小和模型加载速度。

## 结果

已完成。

本次改动落在 `src/qwen_rolebot/training.py`、`src/qwen_rolebot/qt_ui.py`、`scripts/train_qlora.py` 和 `README.md`。训练模块新增了 `smoke`、`fast`、`balanced`、`quality` 四个档位，训练配置可以控制序列长度、最大步数、学习率、梯度累积、LoRA rank 和 alpha。训练前新增 JSONL 检查，可以统计记录数、坏行、缺少 user/assistant 的样本、重复样本和平均长度。

PySide6 界面里，训练页新增训练档位、参数输入和“检查训练集”按钮；角色卡页新增推理性能模板、检查角色卡、复制为新角色、导入 JSON、导出 JSON。复制角色时会清空 adapter 和图标路径，避免新角色误用旧角色微调结果。

为了照顾 8GB 显存，QLoRA 默认训练链路启用 TF32 许可、`paged_adamw_8bit` 优化器和 `group_by_length`，并把快速训练档位控制在较短序列和较小 LoRA rank。真正长时间训练仍需根据显卡和数据集大小决定。

验证结果：

- `.\.venv\Scripts\python.exe -m compileall src scripts main.py` 通过。
- `.\.venv\Scripts\python.exe scripts\smoke_test.py` 通过。
- `.\.venv\Scripts\python.exe scripts\train_qlora.py --dataset datasets\role_research\爱弥斯_roleplay_sft.jsonl --check-dataset` 通过，检测到 160 条合法训练样本。
- 已同步到 `release/QwenRoleBot`，并对 release 中的 `src` 和 `scripts` 再次编译通过。
