# 角色卡编辑与爬虫质量优化执行记录

## 目标

这次改动解决两个实际体验问题：角色卡页面需要能选择已有角色卡并手动编辑；关键词爬取虽然能跑通，但生成出的角色身份感还不够稳，需要扩大自动找资料的范围，并在清洗、事实抽取、角色卡草稿和 QLoRA JSONL 生成时优先保留身份、来历、职责、关系和性格信息。

## 执行计划

1. 查看当前 PySide6 UI、Tkinter 备用 UI、爬虫、角色研究和数据集生成模块，保持原有逻辑结构。
2. 在角色卡页面增加“选择要编辑的角色卡”，切换后把对应角色卡写入表单，保存后同步聊天、爬虫和微调页的角色列表。
3. 扩大自动资料发现范围：增加更多通用百科、游戏 Wiki、社区资料站点的优先级，并用多组查询词进行搜索，不再只搜一条关键词。
4. 优化清洗和摘要：过滤更多目录、页脚、评论、登录、参考资料等网页杂质，同时优先抽取和角色身份相关的句子。
5. 优化角色卡和训练集生成：身份问答样本要更密，角色卡草稿要把“我是谁、来自哪里、职责是什么、和用户如何相处”放在前面。
6. 运行编译和关键脚本检查，再同步 release 目录中的对应源码。

## 风险

全网搜索受网络环境影响，程序只能尽量多构造候选来源并排序；不是每个搜索引擎每次都稳定返回。爬虫仍然需要遵守公开网页访问规则，程序会继续过滤登录页、隐私页、图片包和非文本文件。

## 结果

已完成。

本次修改了主源码和 release 源码副本中的以下模块：`qt_ui.py`、`ui.py`、`crawler.py`、`role_research.py`、`role_dataset_builder.py`、`scripts/research_role_to_jsonl.py`。

角色卡页面现在支持先选择已有角色卡，再手动编辑名称、人设、语气、安全边界、工具策略、专长知识包、推理预设和 QLoRA Adapter 路径。保存后会同步聊天、爬虫、微调页面的角色下拉框，并写入应用日志。

自动资料发现已扩大为多查询词搜索，会围绕角色设定、身份、背景、人物介绍、官方资料、wiki profile、backstory 等方向找资料；候选排序会偏向百科、Wiki、角色档案和背景资料页，降低配装、数值、素材、攻略页权重。

数据清洗新增了更多网页杂质过滤项，包括目录、页面工具、参考链接、评论、页脚、Fandom 页面工具、登录注册、社区活动等。摘要阶段会优先挑身份、职责、来历、关系和性格相关句子。

角色训练集生成已增加身份问答密度，并把“我是谁、我来自哪里、我的职责是什么、我和用户是什么关系”作为高频第一人称样本。角色卡草稿也会优先把身份锚点写进 persona 和 skill_pack，减少模型只像资料摘要助手、不像角色本人的问题。

验证命令：

```powershell
.\.venv\Scripts\python.exe -m compileall src scripts
.\.venv\Scripts\python.exe scripts\smoke_test.py
.\.venv\Scripts\python.exe scripts\research_role_to_jsonl.py --keyword 守岸人 --no-search --discover-only --max-sources 8
.\.venv\Scripts\python.exe -m compileall release\QwenRoleBot\src release\QwenRoleBot\scripts
.\.venv\Scripts\python.exe release\QwenRoleBot\scripts\research_role_to_jsonl.py --keyword 守岸人 --no-search --discover-only --max-sources 8
```

验证结果：主目录 smoke test passed；主目录和 release 目录 compileall 通过；守岸人候选源发现能输出 Wuthering.gg、Fandom Backstory、Fandom Shorekeeper、中文 Wiki、Black Shores、百度百科、官方资料候选、萌娘百科等候选。
