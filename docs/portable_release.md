# Windows 可移植交付说明

`release/QwenRoleBot` 是推荐交付目录。它应该包含：

- `QwenRoleBot.exe` 或 `start.bat`
- `src/`
- `config/`
- `data/`
- `logs/`
- `models/`
- `outputs/lora_adapter/`
- `README.md`
- `docs/`

模型文件很大时，不建议塞进 exe。保持模型在 `models/` 目录中，程序会使用相对路径查找。若教学平台不允许上传大文件，把模型单独上传网盘，并在压缩包中放入 `大文件网盘链接.txt`。

目标电脑没有 NVIDIA GPU 时，程序仍能打开 GUI，数据库和工具功能可以正常演示。本地大模型推理会明显变慢，课程验收时建议优先在有 GPU 的电脑上演示真实推理。
