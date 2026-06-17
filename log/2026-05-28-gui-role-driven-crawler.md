# 2026-05-28 GUI 角色驱动爬虫模块执行记录

## 目标

把“根据角色卡需求去网上爬取资料、清洗、审核、去重、生成 QLoRA JSONL”做成程序自身功能，而不是只由开发者在外部手动执行脚本。

用户希望在 GUI 里选择角色卡，填写角色数据需求和资料 URL，程序能先生成爬取计划，再执行爬取清洗，最后输出 `.jsonl` 文件。

## 计划

1. 新增角色驱动爬取计划服务，读取角色卡的人设、专长包、语气和安全边界，生成可解释的爬取计划。
2. 爬取计划包含：角色名、需求摘要、推荐关键词、清洗重点、拒绝内容、来源 URL、输出路径、审核模式。
3. 命令行脚本支持 `--role-card`、`--requirement`、`--plan-only`，以后用户不需要我手动改脚本。
4. 基础 Tkinter UI 增加“网络爬虫”页面。
5. 黑海岸 PySide6 UI 增加“网络爬虫”页面。
6. 执行时后台线程运行，避免 GUI 卡死。
7. release 打包同步包含新增模块。

## 风险

程序可以自动爬取用户提供的 URL 或配置文件中的 URL，但不会绕过网站反爬或登录限制。部分网站可能 403，需要换公开可访问页面。AI 审核模式会更慢，默认使用规则审核。

## 执行结果

已完成底层脚本入口：

- `src/qwen_rolebot/crawler.py` 新增 `CrawlPlan` 和 `RoleCrawlerPlanner`。
- `scripts/crawl_clean_to_jsonl.py` 现在支持 `--role-card`、`--requirement`、`--plan-only`。
- 守岸人如果没有手动传 URL 文件，会优先读取 `config/crawler_sources_shorekeeper.txt`。

已完成 GUI 入口：

- 默认基础 UI `src/qwen_rolebot/ui.py` 新增“网络爬虫”页。
- 黑海岸 UI `src/qwen_rolebot/qt_ui.py` 新增“网络爬虫”页。
- 用户可以选择角色卡、填写资料需求、填写 URL、生成爬取计划、后台执行清洗导出 JSONL。

已更新说明文档：

- `README.md`
- `docs/crawler_and_rolecard_optimization.md`
- `docs/tech_stack_feature_checklist.md`

验证结果：

- `.\.venv\Scripts\python.exe -m compileall main.py src scripts` 通过。
- `.\.venv\Scripts\python.exe .\scripts\smoke_test.py` 通过。
- `.\.venv\Scripts\python.exe .\scripts\crawl_clean_to_jsonl.py --role-card 守岸人 --requirement "整理守岸人的公开资料，生成适合 QLoRA 的事实摘要和原创问答素材。" --plan-only` 通过，能输出角色卡驱动爬取计划。
- 联网小样爬取 `https://wuthering.gg/characters/shorekeeper` 成功，写出 `datasets/shorekeeper_crawled_clean.jsonl`，共 6 条标准 `messages` 记录。
- `scripts/package_release.ps1` 已同步 release。
- release 烟测通过。普通沙箱从 release 当前目录写 SQLite 会被限制，使用授权运行后通过，说明 release 目录和程序链路正常。

额外修复：

- `scripts/package_release.ps1` 现在固定创建 `outputs/` 和 `data/notes/`，避免可拷贝版本首次启动缺少运行目录。
- 新增 `scripts/init_release_db.py`，打包时生成干净的 `data/app.db` 模板，只包含默认管理员、默认角色卡和基础表结构，不携带开发机聊天记录。
