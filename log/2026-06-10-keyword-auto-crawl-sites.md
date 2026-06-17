# 2026-06-10 关键词自动寻找爬取网站计划

## 目标

现在网络爬虫页如果点击“开始爬取生成 JSONL”，必须先手动填 URL。用户希望只输入角色关键词，程序就能自己去找可爬取的网站，再进入原来的清洗、审核、去重和 JSONL 导出流程。

## 执行思路

项目里已经有 `RoleSourceDiscoverer`，它能根据关键词、需求和少量人工 URL 找候选资料源。这个能力目前主要服务“关键词研究”。本次不重写搜索逻辑，而是把它接到普通爬虫流程里：如果用户没有填 URL，就读取“角色关键词”；如果关键词存在，就自动发现候选网站，写入日志，再构建爬取计划并执行。

PySide6 黑海岸 UI 和 Tkinter 备用 UI 都要同步。界面文案会把“资料 URL”改成“可选”，日志里要明确显示“正在自动找网站”“已选择哪些 URL”“开始爬取”。如果关键词也没填，再提醒用户至少填关键词或 URL。

命令行脚本也补一个入口，让 `crawl_clean_to_jsonl.py` 支持 `--keyword` 自动发现 URL，方便以后批量生成基础清洗数据，不只能靠 GUI。

## 预计改动文件

- `src/qwen_rolebot/qt_ui.py`
- `src/qwen_rolebot/ui.py`
- `scripts/crawl_clean_to_jsonl.py`

## 风险

自动找网站依赖搜索引擎和目标页面可访问性，可能会遇到网络慢、页面失败、搜索结果质量一般的问题。程序需要把候选 URL 打在日志里，让用户能看到它到底选了哪些来源，也方便手动删改。

## 验证计划

先跑 Python 编译和 smoke test。再用命令行做一次 `--keyword 守岸人 --discover-only` 验证能找到候选网站；做一次 `--keyword 测试补充 --max-sources 0` 验证没有 URL 时也能走通空数据流程。GUI 部分通过代码编译和关键路径检查确认。

## 结果

已完成。

本次把“关键词自动找网站”接入了普通爬虫流程。现在网络爬虫页不再强制要求用户先手动填 URL：如果资料 URL 为空，但用户填写了角色关键词，程序会自动寻找候选资料网站，把候选来源写进日志，然后继续执行清洗、审核、去重和 JSONL 导出。

界面上也新增了“自动寻找网站”按钮。用户可以先点这个按钮，让程序把候选 URL 自动填进资料 URL 输入框；也可以直接点“开始爬取生成 JSONL”，程序会在没有 URL 时自动寻找网站后继续爬取。PySide6 黑海岸 UI 和 Tkinter 备用 UI 都已同步。

命令行爬虫也补了关键词入口：`scripts/crawl_clean_to_jsonl.py` 现在支持 `--keyword`、`--discover-only`、`--no-search` 和 `--max-sources`。这样以后批量生成清洗数据时，不必每次手动准备 URL 文件。

验证结果：

- `python -m compileall main.py src scripts` 通过。
- `scripts/smoke_test.py` 通过。
- `crawl_clean_to_jsonl.py --role-name 测试角色 --keyword 守岸人 --no-search --discover-only --max-sources 3` 通过，能只靠关键词列出候选网站。
- `crawl_clean_to_jsonl.py --role-name 测试角色 --keyword 守岸人 --no-search --plan-only --max-sources 2` 通过，能把自动发现的网站写进爬取计划。
- 已同步到 `release/QwenRoleBot`，release 版本的改动文件编译通过，release smoke test 通过。
