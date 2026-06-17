# 2026-05-28 网络爬虫与角色卡优化执行记录

## 目标

新增一个网络爬虫数据管线：从网页抓取资料，提取正文，清洗目录、版权、导航等冗余信息，进行“干净度”审核和去重，最后生成 QLoRA 可读取的 `messages` JSONL。

同时优化角色卡模块：角色不再只有人设、语气、安全边界，还可以带“专长知识包”和“模型推理预设”。第一版先以“守岸人”为例，让它带上角色资料整理、黑海岸设定边界、本地项目协助、微调数据清洗等知识点，并给它独立的生成长度、上下文条数和采样设置。

## 计划

1. 扩展 SQLite 的 `role_cards` 表，新增 `skill_pack` 和 `model_preset` 字段，并兼容旧数据库。
2. 更新默认角色卡配置，给守岸人加入第一版角色专长包和推理参数。
3. 修改 `LocalLLM`，让 system prompt 能读取 `skill_pack`，生成时能读取角色自己的 `model_preset`。
4. 新增 `src/qwen_rolebot/crawler.py`，实现抓取、正文抽取、清洗、审核、去重、切块和 JSONL 输出。
5. 新增 `scripts/crawl_clean_to_jsonl.py`，提供命令行入口。
6. 增加一个守岸人爬虫 URL 示例配置。
7. 增加 GUI 网络爬虫入口，让用户自己根据角色卡需求填写 URL、生成计划并导出 QLoRA JSONL。
8. 运行语法检查、smoke test 和联网小样测试。

## 风险

网络抓取结果取决于网页结构、网络状态和对方网站限制。第一版只做通用 HTML 正文抽取，不做复杂反爬绕过。版权处理是“去掉明显版权/目录/导航/广告/页脚等冗余信息，避免大段原文直接照搬”，不是法律意义上的版权保证。

## 执行结果

已完成。

角色卡侧已经支持 `skill_pack` 和 `model_preset`，守岸人角色带有第一版专长包，并限制 prompt 总长度、上下文条数和输出 token，避免 8GB 显存下导入角色卡后越聊越慢。

爬虫侧已经实现网页抓取、正文抽取、清洗、规则/本地 AI 审核、精确与近似去重、QLoRA `messages` JSONL 导出。命令行支持 `--role-card`、`--requirement`、`--plan-only`，不再需要开发者每次手动改脚本。

GUI 侧已经在默认 Tkinter UI 和黑海岸 PySide6 UI 中加入“网络爬虫”页面。用户可以自己选角色卡、写需求、填 URL、生成计划、后台执行爬取清洗并导出 JSONL。

验证结果：`compileall` 通过，主项目 `smoke_test.py` 通过；联网小样抓取 `https://wuthering.gg/characters/shorekeeper` 成功，生成 `datasets/shorekeeper_crawled_clean.jsonl`，共 6 条合法 `system/user/assistant` 训练记录。
