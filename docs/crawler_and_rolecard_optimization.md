# 网络爬虫与角色卡优化说明

## 网络爬虫模块做什么

新增的爬虫不是简单把网页原文保存下来，而是按“抓取、抽正文、清洗、审核、去重、导出”的顺序处理数据。

运行入口是：

```powershell
.\.venv\Scripts\python.exe .\scripts\crawl_clean_to_jsonl.py --url-file .\config\crawler_sources_shorekeeper.txt --output .\datasets\shorekeeper_crawled_clean.jsonl --role-name 守岸人
```

如果想让程序直接读取已经保存的角色卡，并根据角色需求生成爬取计划，可以这样运行：

```powershell
.\.venv\Scripts\python.exe .\scripts\crawl_clean_to_jsonl.py --role-card 守岸人 --requirement "整理守岸人的公开资料，生成适合 QLoRA 的事实摘要和原创问答素材。" --plan-only
```

去掉 `--plan-only` 后，程序会按同一份计划实际抓取、清洗、审核、去重并写出 JSONL。没有手动传 `--url-file` 时，守岸人会默认读取 `config/crawler_sources_shorekeeper.txt`。

现在 GUI 里也有入口。默认基础版 `start.bat` 和黑海岸版 `start_blackshore.bat` 都能看到“网络爬虫”页面。操作方式很直白：先选角色卡，写清楚你想要什么训练资料，再填公开网页 URL，点“生成爬取计划”检查方向，确认没问题后点“开始爬取生成 JSONL”。这样以后做新角色时，不需要每次都让我手动帮你爬。

## 关键词角色研究

如果手里没有 URL，也可以直接输入角色关键词。程序会先按关键词寻找候选资料源，再让用户看到使用了哪些来源，后续仍然复用现有爬虫清洗链路。

命令行入口是：

```powershell
.\.venv\Scripts\python.exe .\scripts\research_role_to_jsonl.py --keyword 守岸人 --requirement "整理角色身份、背景、性格和说话方式"
```

只查看候选资料源，不执行爬取：

```powershell
.\.venv\Scripts\python.exe .\scripts\research_role_to_jsonl.py --keyword 守岸人 --discover-only
```

这个流程会输出三类文件：

第一类是清洗后的资料摘要 JSONL，默认类似 `datasets/守岸人_crawled_clean.jsonl`。它保留“这段网页资料有哪些事实要点”。

第二类是角色化训练 JSONL，默认在 `datasets/role_research/` 下。它不会只复述网页，而是生成身份问答、设定问答、语气示范、安全拒绝、白名单工具说明和项目协助样本。

第三类是研究记录 Markdown，默认在 `data_sources/role_research/` 下，记录候选来源、实际使用 URL、资料要点、角色卡草稿和输出位置。

GUI 里的“网络爬虫”页面也有“角色关键词”输入框。填关键词后点“关键词生成角色卡+JSONL”，程序会自动保存角色卡到 SQLite，并写出训练数据集。原来的手动 URL 模式仍然保留，适合自动搜索不准时兜底。

它会做这些事：

先用 `requests` 把网页 HTML 抓下来，再用 Python 自带的 `HTMLParser` 提取可读文本。提取时会跳过 `script`、`style`、`nav`、`header`、`footer`、`aside` 等页面结构，尽量只保留正文。

清洗阶段会删除明显的版权、目录、导航、广告、登录注册、隐私政策、备案号、免责声明等冗余行。它还会去掉重复短行，合并多余空白，把正文切成适合训练的小段。

审核阶段默认使用规则审核。规则会拒绝太短、链接密度太高、仍含较多版权/目录/页面杂质、疑似包含密码或密钥的文本。如果要让本地模型参与复审，可以加：

```powershell
--audit-mode hybrid
```

这个模式会在规则通过后，再调用本地模型做一轮“是否干净”的简短判断。它更接近“AI 审核”，但会慢一些，所以建议正式大量抓取前先小规模测试。

去重阶段会先做精确 hash，再用字符 shingles 做相似度判断，过滤高度相似的段落，减少同一网页导航或相同资料反复进入训练集。

最后导出的 JSONL 是 QLoRA 可读取的 `messages` 格式，每行类似：

```json
{"messages":[{"role":"system","content":"..."},{"role":"user","content":"..."},{"role":"assistant","content":"..."}],"meta":{"source":"...","title":"...","chars":123}}
```

当前实现文件：

- `src/qwen_rolebot/crawler.py`
- `src/qwen_rolebot/role_research.py`
- `src/qwen_rolebot/role_dataset_builder.py`
- `scripts/crawl_clean_to_jsonl.py`
- `scripts/research_role_to_jsonl.py`
- `config/crawler_sources_shorekeeper.txt`
- `src/qwen_rolebot/ui.py`
- `src/qwen_rolebot/qt_ui.py`

## 角色卡优化做什么

原来的角色卡主要有人设、语气、安全边界和工具策略。现在新增了两项：

- `skill_pack`：角色专长知识包，类似一个轻量 skill。它告诉模型这个角色擅长什么、面对某类任务应该怎么组织回答。
- `model_preset`：角色推理预设。它可以控制这个角色默认生成长度、最近上下文条数、是否采样、prompt 中专长包保留多少字符等。

以守岸人为例，现在它的 `skill_pack` 会强调：

- 只作为本地项目中的角色扮演助手，不冒充官方服务器。
- 可以使用星海、信标、潮汐、Tethys System 等轻量意象，但回答必须具体可用。
- 能协助解释 Qwen3-1.7B 本地部署、QLoRA 数据集、SQLite 记录、白名单工具和 release 打包。
- 整理资料时要摘要化、去重、去版权冗余，保留事实要点和原创问答。
- 危险电脑操作必须交给 Python 白名单安全层拒绝或校验。

守岸人的 `model_preset` 第一版是：

```json
{
  "max_new_tokens": 96,
  "recent_context_messages": 3,
  "do_sample": false,
  "prompt_skill_chars": 340,
  "prompt_persona_chars": 260,
  "prompt_total_chars": 1100
}
```

这代表守岸人可以保留一定角色表达空间，但仍然保持较短上下文和确定性输出，避免本地模型变慢。

## 角色卡对 8GB 显存的影响

角色卡导入后不会直接占用显存，但它会变成每次对话的 system prompt。prompt 越长，模型需要处理的上下文越长，显存里的 KV cache 也会增加，回答速度会变慢。8GB 显存下尤其不能把一整份角色资料原封不动塞进 prompt。

所以当前做了三层保护：

第一，角色卡可以保存较长的 `skill_pack`，但真正进入模型前会按 `prompt_skill_chars` 截断。

第二，整段 system prompt 还会再按 `prompt_total_chars` 做总预算裁剪。守岸人默认是 1100 字符左右，普通本地助手默认更短。

第三，用户在界面里编辑 `model_preset` 时，程序会把参数限制在安全范围内：`recent_context_messages` 最多 4 条，`max_new_tokens` 最多 192，`prompt_total_chars` 最多 1800。这样即使导入了很大的角色卡，也不会一下把 8GB 显存拖爆。

如果以后添加“软件架构师”角色，可以给它更偏工程统筹的 `skill_pack`，但建议仍然遵守这个范围：上下文 3-4 条、输出 128-160 tokens、prompt 总预算不超过 1500-1800 字符。

后续要做“软件架构师”这类角色时，不需要改模型底层，只要给角色卡配置对应的 `skill_pack`，例如需求拆解、模块边界、架构图、技术选型、风险评估、迭代计划，再给它更长一点的 `max_new_tokens` 和上下文条数即可。
