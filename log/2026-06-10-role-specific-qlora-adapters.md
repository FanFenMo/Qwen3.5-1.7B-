# 2026-06-10 角色卡绑定独立 QLoRA Adapter 计划

## 目标

当前项目只有一个固定 LoRA adapter 路径，默认指向 `outputs/shorekeeper_lora_adapter_qwen3_1_7b`。这样即使用户切换到“本地助手”或其他角色，也可能仍然加载守岸人的微调结果。用户希望每个角色卡能单独绑定自己的 QLoRA 微调文件，加载对应角色卡时，对模型加入对应 adapter。

## 执行思路

不把 LoRA adapter 合并进基础模型，也不为每个角色复制一份基础模型。保留一个基础模型 `models/qwen3-1.7b`，每个角色卡新增 `adapter_path` 字段，用来保存这个角色自己的 LoRA adapter 目录。

推理时读取当前角色卡的 `adapter_path`。如果该路径存在并包含 `adapter_config.json`，就加载这个角色的 adapter；如果为空或不存在，就只用基础模型和角色卡 prompt。为了避免 8GB 显存同时挂多个 adapter，本次采用保守方案：角色切换到不同 adapter 时，释放旧模型并重新加载基础模型 + 新 adapter。这样切换角色会慢一点，但显存更稳定。

## 预计改动文件

- `src/qwen_rolebot/db.py`
- `src/qwen_rolebot/role_cards.py`
- `src/qwen_rolebot/llm_core.py`
- `src/qwen_rolebot/ui.py`
- `src/qwen_rolebot/qt_ui.py`

## 风险

第一次加载某个角色 adapter 会慢一些。切换到另一个 adapter 时会重新加载模型，速度不如一直使用同一个 adapter，但更适合 8GB 显存和课程演示稳定性。如果角色卡填错 adapter 路径，程序应记录日志并退回基础模型，而不是直接崩溃。

## 验证计划

先跑编译和 smoke test。再检查默认角色卡中“守岸人”是否带 adapter 路径，本地助手是否不绑定 adapter。最后验证 release 同步后的 smoke test。

## 结果

已完成。

本次把 LoRA adapter 从“全局固定路径”改成了“角色卡单独绑定路径”。角色卡新增 `adapter_path` 字段，SQLite 会自动补列，`config/role_cards.json` 也已同步。默认情况下，“本地助手”和“璃月”不绑定 adapter，只使用基础模型 + 角色卡 prompt；“守岸人”绑定 `outputs/shorekeeper_lora_adapter_qwen3_1_7b`。

推理层 `LocalLLM` 已改为读取当前角色卡的 `adapter_path`。如果路径存在并包含 `adapter_config.json`，就加载基础模型后挂载该角色的 LoRA adapter；如果路径为空或文件不存在，就只加载基础模型，并写入日志。切换到不同 adapter 时会释放旧模型并重新加载，优先保证 8GB 显存下稳定运行。

PySide6 和 Tkinter 的角色卡编辑页都新增了“QLoRA Adapter 路径”。训练页新增“绑定角色”，输出目录会按角色生成默认 adapter 路径。训练成功后，程序会把输出目录自动写回对应角色卡的 `adapter_path`，并重置已加载模型，下一次聊天会使用新 adapter。

验证结果：

- `python -m compileall main.py src scripts` 通过。
- `scripts/smoke_test.py` 通过。
- 数据库默认角色卡检查通过：本地助手 adapter 为空，守岸人 adapter 为 `outputs/shorekeeper_lora_adapter_qwen3_1_7b`，璃月 adapter 为空。
- 已同步到 `release/QwenRoleBot`，release 相关文件编译通过，release smoke test 通过。
