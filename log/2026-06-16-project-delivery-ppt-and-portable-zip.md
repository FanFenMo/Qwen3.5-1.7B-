# Project delivery PPT and portable zip

- 生成项目展示 PPT：outputs/project_delivery/百答-Qwen3-1.7B本地角色工作台-项目展示.pptx
- 生成对应 Markdown 文稿：outputs/project_delivery/百答-Qwen3-1.7B本地角色工作台-项目展示文稿.md
- PPT 共 10 页，采用暗蓝星空工作台风格，内容聚焦功能、技术栈、角色卡能力层、数据到训练链路、本地安全与交付。
- 角色卡创新点按当前实现解释为 skill_pack + model_preset + adapter_path 的轻量能力编排层。
- 已渲染逐页 PNG 与 deck montage，并修复第 4 页文字挤压和过白话标题。
- 生成不含基础模型的可移植包：outputs/project_delivery/QwenRoleBot-portable-no-base-model-20260616-232127.zip
- zip 检查结果：76 个条目，BadModelEntries=0，BadCacheEntries=0，包含 PPT 与 Markdown 文稿。
- 基础模型 models/qwen3-1.7b 已从 zip 中排除，并在 models/README_基础模型需单独下载.txt 写入恢复说明。
