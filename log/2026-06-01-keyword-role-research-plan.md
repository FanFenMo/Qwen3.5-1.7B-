# 2026-06-01 关键词角色研究与数据集生成执行记录

## 目标

在当前项目中新增“输入角色关键词，自动寻找资料，生成角色卡和 QLoRA 微调数据集”的能力。

这次不推翻已有网络爬虫模块。现有 `crawler.py` 继续负责网页抓取、正文抽取、版权/目录清洗、审核、去重和基础 JSONL 导出。新增模块只做三件事：关键词找资料源、从干净资料生成角色卡草稿、把资料转成更像角色本人的训练问答。

## 计划

1. 检查当前 `crawler.py`、Tkinter UI、PySide6 UI 和角色卡保存逻辑。
2. 新增 `role_research.py`，负责关键词资料发现、候选 URL、角色卡草稿生成和完整研究流程。
3. 新增 `role_dataset_builder.py`，负责把干净资料和角色卡转成角色化 QLoRA 训练样本。
4. 新增命令行脚本 `scripts/research_role_to_jsonl.py`，方便不打开 GUI 也能跑。
5. 在默认 UI 和黑海岸 UI 的“网络爬虫”页增加关键词入口，保留手动 URL 模式。
6. 更新 README、技术栈清单和爬虫说明文档。
7. 运行语法检查、smoke test 和关键词小样计划验证。

## 风险

搜索结果可能不稳定，部分站点可能反爬或返回无关网页。第一版会优先让用户看到候选 URL，并保留手动 URL 输入，不做强制全自动训练。生成 LoRA adapter 仍放在训练页手动执行，避免 8GB 显存下误触重任务。

## 执行结果

已完成。

新增模块：

- `src/qwen_rolebot/role_research.py`：关键词资料发现、候选 URL 排序、角色卡草稿生成、研究记录 Markdown 输出。
- `src/qwen_rolebot/role_dataset_builder.py`：把干净资料转成角色化 QLoRA 样本，覆盖身份问答、设定问答、语气示范、安全拒绝、白名单工具和项目协助。
- `scripts/research_role_to_jsonl.py`：命令行入口，支持 `--keyword`、`--discover-only`、`--save-card`、`--url`、`--no-search`。

GUI 更新：

- 默认 Tkinter UI 的“网络爬虫”页新增“角色关键词”输入框和“关键词生成角色卡+JSONL”按钮。
- 黑海岸 PySide6 UI 的“网络爬虫”页同步新增关键词研究入口。
- 原来的手动 URL 爬取模式保留。

文档更新：

- `README.md`
- `docs/crawler_and_rolecard_optimization.md`
- `docs/tech_stack_feature_checklist.md`

验证结果：

- `.\.venv\Scripts\python.exe -m compileall main.py src scripts` 通过。
- `.\.venv\Scripts\python.exe .\scripts\smoke_test.py` 通过。
- `.\.venv\Scripts\python.exe .\scripts\research_role_to_jsonl.py --keyword 守岸人 --no-search --discover-only --max-sources 4` 通过，能列出候选资料源。
- 联网小样通过：`research_role_to_jsonl.py --keyword 守岸人 --no-search --max-sources 1 --target-records 20` 成功生成 `datasets/role_research/shorekeeper_keyword_roleplay_smoke.jsonl`，共 20 条标准 `system/user/assistant` 训练样本。
- `scripts/package_release.ps1` 已同步 release。
- release 目录 smoke test 通过。

质量修正：

首次小样发现英文技能机制文本会被拼进训练问句，例如技能数值、HP、Resonance Skill、Normal Attack 等。已在 `crawler.py` 和 `role_dataset_builder.py` 增强过滤，并让英文设定事实不再拆出英文词当中文问题主题。
