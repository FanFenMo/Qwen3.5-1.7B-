"""Keyword-driven role source discovery, role card drafting, and dataset export."""

from __future__ import annotations

import html
import json
import re
from dataclasses import dataclass, field
from html.parser import HTMLParser
from pathlib import Path
from typing import Any, Callable
from urllib.parse import parse_qs, quote, unquote, urljoin, urlparse

import requests

from .crawler import CrawlConfig, crawl_clean_export, default_output_path, safe_role_filename
from .role_dataset_builder import (
    build_roleplay_records,
    default_roleplay_dataset_path,
    extract_facts,
    extract_identity_facts,
    load_crawl_records,
    save_roleplay_dataset,
)
from .role_icons import ensure_role_icon, is_black_flower_role


SEARCH_USER_AGENT = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) QwenRoleBotResearch/1.0"
BLOCKED_DOMAINS = {
    "bing.com",
    "www.bing.com",
    "duckduckgo.com",
    "www.google.com",
    "google.com",
    "baidu.com",
    "www.baidu.com",
}
PREFERRED_DOMAINS = {
    "baike.baidu.com": 2.0,
    "zh.moegirl.org.cn": 1.4,
    "mzh.moegirl.org.cn": 1.2,
    "wiki.biligame.com": 1.5,
    "wiki.gg": 1.5,
    "fandom.com": 1.4,
    "miraheze.org": 1.1,
    "gamekee.com": 1.2,
    "www.taptap.cn": 1.0,
    "www.hoyolab.com": 1.0,
    "hoyolab.com": 1.0,
    "prydwen.gg": 1.2,
    "game8.co": 1.0,
    "gamewith.jp": 1.0,
    "gamewith.net": 1.0,
    "wutheringwaves.fandom.com": 2.0,
    "wuthering.gg": 2.0,
    "wutheringwaves.kurogames.com": 1.8,
}

SEARCH_QUERY_PATTERNS = [
    "{keyword} {requirement}",
    "{keyword} 角色设定 身份 背景",
    "{keyword} 人物介绍 角色故事 性格",
    "{keyword} 官方 角色介绍",
    "{keyword} wiki profile character backstory",
    "{keyword} 语音 台词 性格 资料",
]


@dataclass
class SourceCandidate:
    url: str
    title: str = ""
    snippet: str = ""
    source: str = "candidate"
    score: float = 0.0

    def to_markdown(self) -> str:
        title = self.title or self.url
        snippet = f"\n  {self.snippet}" if self.snippet else ""
        return f"- [{title}]({self.url}) score={self.score:.1f} source={self.source}{snippet}"


@dataclass
class RoleResearchConfig:
    keyword: str
    requirement: str = ""
    seed_urls: list[str] = field(default_factory=list)
    search_web: bool = True
    max_sources: int = 8
    timeout: int = 20
    audit_mode: str = "rules"
    facts_output_path: Path | None = None
    dataset_output_path: Path | None = None
    target_records: int = 160
    base_role_card: dict[str, Any] | None = None
    save_as_new_role: bool = True
    log_callback: Callable[[str], None] | None = None


@dataclass
class RoleResearchResult:
    keyword: str
    candidates: list[SourceCandidate]
    selected_urls: list[str]
    role_card: dict[str, Any]
    crawl_report: dict[str, Any]
    dataset_report: dict[str, Any]
    facts: list[str]
    sources_path: str

    def to_markdown(self) -> str:
        candidates = "\n".join(item.to_markdown() for item in self.candidates) or "- 没有候选资料源。"
        facts = "\n".join(f"- {fact}" for fact in self.facts[:12]) or "- 暂无干净资料，已生成基础角色卡。"
        card = json.dumps(self.role_card, ensure_ascii=False, indent=2)
        errors = self.crawl_report.get("errors") or []
        error_text = "\n".join(f"- {item.get('url', '')}：{item.get('error', '')}" for item in errors) or "- 无"
        return (
            f"# {self.keyword} 角色研究结果\n\n"
            f"## 候选资料源\n\n{candidates}\n\n"
            f"## 已使用 URL\n\n" + "\n".join(f"- {url}" for url in self.selected_urls) + "\n\n"
            f"## 爬取结果\n\n"
            f"- URL 数：{self.crawl_report.get('urls', 0)}\n"
            f"- 原始片段：{self.crawl_report.get('raw_chunks', 0)}\n"
            f"- 去重片段：{self.crawl_report.get('clean_chunks', 0)}\n"
            f"- 基础资料记录：{self.crawl_report.get('records', 0)}\n"
            f"- 错误：\n{error_text}\n\n"
            f"## 资料要点\n\n{facts}\n\n"
            f"## 角色卡草稿\n\n```json\n{card}\n```\n\n"
            f"## 输出\n\n"
            f"- 清洗资料 JSONL：`{self.crawl_report.get('output_path', '')}`\n"
            f"- 角色训练 JSONL：`{self.dataset_report.get('output_path', '')}`\n"
            f"- 资料记录：`{self.sources_path}`\n"
        )


class SearchResultParser(HTMLParser):
    def __init__(self, base_url: str) -> None:
        super().__init__(convert_charrefs=True)
        self.base_url = base_url
        self.links: list[SourceCandidate] = []
        self._href = ""
        self._text_parts: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag.lower() != "a":
            return
        attrs_dict = {key.lower(): value or "" for key, value in attrs}
        href = attrs_dict.get("href", "")
        if href:
            self._href = href
            self._text_parts = []

    def handle_data(self, data: str) -> None:
        if self._href:
            text = data.strip()
            if text:
                self._text_parts.append(text)

    def handle_endtag(self, tag: str) -> None:
        if tag.lower() != "a" or not self._href:
            return
        url = normalize_search_url(urljoin(self.base_url, self._href))
        title = normalize_space(" ".join(self._text_parts))
        if is_public_http_url(url) and title:
            self.links.append(SourceCandidate(url=url, title=title, source="search"))
        self._href = ""
        self._text_parts = []


class RoleSourceDiscoverer:
    def __init__(self, timeout: int = 20) -> None:
        self.timeout = timeout

    def discover(self, keyword: str, requirement: str = "", seed_urls: list[str] | None = None, search_web: bool = True) -> list[SourceCandidate]:
        candidates: list[SourceCandidate] = []
        for url in seed_urls or []:
            if is_public_http_url(url):
                candidates.append(SourceCandidate(url=url, title="用户提供资料源", source="manual", score=8.0))
        candidates.extend(self._known_candidates(keyword))
        if search_web:
            for query in self._build_queries(keyword, requirement):
                candidates.extend(self._search_duckduckgo(query))
                candidates.extend(self._search_bing(query))
        return rank_candidates(candidates, keyword)[:24]

    def _build_queries(self, keyword: str, requirement: str = "") -> list[str]:
        requirement = normalize_space(requirement)[:120] or "角色资料 设定"
        queries: list[str] = []
        for pattern in SEARCH_QUERY_PATTERNS:
            query = normalize_space(pattern.format(keyword=keyword, requirement=requirement))
            if query and query not in queries:
                queries.append(query)
        return queries[:6]

    def _known_candidates(self, keyword: str) -> list[SourceCandidate]:
        encoded = quote(keyword)
        items = [
            SourceCandidate(f"https://baike.baidu.com/item/{encoded}", "百度百科候选", source="known", score=4.0),
            SourceCandidate(f"https://zh.moegirl.org.cn/{encoded}", "萌娘百科候选", source="known", score=3.2),
            SourceCandidate(f"https://wiki.biligame.com/mc/{encoded}", "Bilibili 游戏百科候选", source="known", score=3.0),
        ]
        if any(word in keyword for word in ("守岸人", "鸣潮", "黑海岸")):
            items.extend(
                [
                    SourceCandidate("https://wuthering.gg/characters/shorekeeper", "Wuthering.gg Shorekeeper", source="known", score=7.0),
                    SourceCandidate("https://wutheringwaves.fandom.com/wiki/Shorekeeper", "Wuthering Waves Wiki Shorekeeper", source="known", score=6.0),
                    SourceCandidate("https://wutheringwaves.fandom.com/wiki/Shorekeeper/Backstory", "Wuthering Waves Wiki Shorekeeper Backstory", source="known", score=6.3),
                    SourceCandidate("https://wutheringwaves.fandom.com/wiki/Black_Shores", "Wuthering Waves Wiki Black Shores", source="known", score=4.7),
                    SourceCandidate(f"https://wutheringwaves.fandom.com/zh/wiki/{encoded}", "鸣潮 Wiki 中文候选", source="known", score=5.5),
                    SourceCandidate("https://wutheringwaves.kurogames.com/p/en/produce.html", "鸣潮官方资料候选", source="known", score=4.0),
                ]
            )
        return items

    def _search_duckduckgo(self, query: str) -> list[SourceCandidate]:
        url = "https://duckduckgo.com/html/?q=" + quote(query)
        return self._fetch_search(url, "duckduckgo")

    def _search_bing(self, query: str) -> list[SourceCandidate]:
        url = "https://www.bing.com/search?q=" + quote(query)
        return self._fetch_search(url, "bing")

    def _fetch_search(self, url: str, source: str) -> list[SourceCandidate]:
        try:
            response = requests.get(url, timeout=self.timeout, headers={"User-Agent": SEARCH_USER_AGENT})
            response.raise_for_status()
        except requests.RequestException:
            return []
        parser = SearchResultParser(url)
        parser.feed(response.text)
        for item in parser.links:
            item.source = source
        return parser.links[:16]


def research_role(config: RoleResearchConfig) -> RoleResearchResult:
    keyword = config.keyword.strip()
    if not keyword:
        raise ValueError("角色关键词不能为空。")

    def log(message: str) -> None:
        if config.log_callback:
            config.log_callback(message)

    dataset_role_name = keyword
    if config.base_role_card and not config.save_as_new_role:
        dataset_role_name = str(config.base_role_card.get("name") or keyword)
    facts_output = config.facts_output_path or default_output_path(keyword)
    dataset_output = config.dataset_output_path or default_roleplay_dataset_path(dataset_role_name)

    log(f"正在根据关键词“{keyword}”寻找候选资料源。")
    discoverer = RoleSourceDiscoverer(timeout=config.timeout)
    candidates = discoverer.discover(keyword, config.requirement, config.seed_urls, config.search_web)
    selected_urls = [item.url for item in candidates[: config.max_sources]]
    log(f"候选资料源 {len(candidates)} 个，本次选择 {len(selected_urls)} 个。")
    for url in selected_urls[:5]:
        log("使用资料源：" + url)

    crawl_report: dict[str, Any]
    if selected_urls:
        log("开始抓取网页，并执行清洗、审核和去重。")
        crawl_report = crawl_clean_export(
            CrawlConfig(
                urls=selected_urls,
                output_path=facts_output,
                role_name=keyword,
                max_pages=config.max_sources,
                timeout=config.timeout,
                audit_mode=config.audit_mode,
            )
        )
    else:
        log("没有找到可用资料源，先生成空资料文件和基础训练样本。")
        facts_output.parent.mkdir(parents=True, exist_ok=True)
        facts_output.write_text("", encoding="utf-8")
        crawl_report = {"urls": 0, "raw_chunks": 0, "clean_chunks": 0, "records": 0, "output_path": str(facts_output), "errors": []}
    log(
        "清洗完成："
        f"原始片段 {crawl_report.get('raw_chunks', 0)} 个，"
        f"去重后 {crawl_report.get('clean_chunks', 0)} 个，"
        f"基础资料记录 {crawl_report.get('records', 0)} 条。"
    )

    crawl_records = load_crawl_records(facts_output)
    facts = extract_facts(crawl_records, role_name=keyword)
    log(f"抽取可训练事实 {len(facts)} 条。")
    log(f"其中身份相关事实 {len(extract_identity_facts(facts, keyword, limit=20))} 条。")
    if config.base_role_card and not config.save_as_new_role:
        role_card = merge_research_into_role_card(config.base_role_card, keyword, facts, config.requirement, selected_urls)
        log(f"进入补充模式：保留角色卡“{dataset_role_name}”，只生成补充训练 JSONL。")
    else:
        role_card = build_role_card_draft(keyword, facts, config.requirement, selected_urls)
        log(f"已生成新角色卡草稿：{role_card.get('name', keyword)}。")
    log(f"开始生成角色化 QLoRA JSONL，目标样本数 {config.target_records} 条。")
    roleplay_records = build_roleplay_records(role_card, crawl_records, target_records=config.target_records)
    dataset = save_roleplay_dataset(roleplay_records, dataset_output)
    dataset_report = {"output_path": dataset.output_path, "records": dataset.records, "facts": len(facts)}
    log(f"训练 JSONL 已写入：{dataset.output_path}，记录数 {dataset.records} 条。")
    sources_path = write_research_note(keyword, candidates, selected_urls, facts, role_card, crawl_report, dataset_report)
    log(f"研究记录已写入：{sources_path}。")

    return RoleResearchResult(
        keyword=keyword,
        candidates=candidates,
        selected_urls=selected_urls,
        role_card=role_card,
        crawl_report=crawl_report,
        dataset_report=dataset_report,
        facts=facts,
        sources_path=str(sources_path),
    )


def build_role_card_draft(keyword: str, facts: list[str], requirement: str = "", urls: list[str] | None = None) -> dict[str, Any]:
    identity_facts = extract_identity_facts(facts, keyword, limit=6)
    prioritized_facts = identity_facts + [fact for fact in facts if fact not in set(identity_facts)]
    fact_text = " ".join(prioritized_facts[:6])
    persona_facts = "；".join(prioritized_facts[:4]) if prioritized_facts else "资料暂少，后续可以继续补充公开来源。"
    tone = infer_tone(fact_text)
    skill_lines = [
        f"角色关键词：{keyword}",
        "资料来源经过网页清洗、审核和去重后整理。",
        "回答时优先保持角色本人视角，不要像百科条目一样机械复述。",
        "身份锚点：回答“我是谁”时，先说明名字、身份、职责、关系和性格，不先讲网页来源。",
    ]
    for fact in prioritized_facts[:10]:
        skill_lines.append("- " + fact)
    if requirement:
        skill_lines.append("用户数据需求：" + requirement[:180])
    if urls:
        skill_lines.append("候选来源：" + "；".join(urls[:4]))
    card = {
        "name": keyword[:40],
        "persona": (
            f"你是“{keyword}”风格的本地角色助手。你的第一身份锚点是：{persona_facts}。"
            "回答用户问“你是谁”时，要直接用第一人称说明身份、职责、关系和性格，不要先说自己是资料整理结果。"
            "你也能协助整理项目、训练数据和安全电脑轻操作。"
        )[:520],
        "tone": tone,
        "boundaries": (
            "必须说明自己是本地角色扮演助手，不代表官方服务器或官方剧情权限。不得执行删除文件、"
            "修改系统设置、运行任意命令、读取敏感信息或绕过权限。遇到危险请求要拒绝并给出安全替代方案。"
        ),
        "tool_policy": (
            "只允许提出白名单工具意图：get_time、write_note、list_safe_dir、open_readme、open_allowed_path。"
            "真正执行必须交给 Python 安全层校验。"
        ),
        "skill_pack": "\n".join(skill_lines)[:1200],
        "model_preset": {
            "max_new_tokens": 96,
            "recent_context_messages": 3,
            "do_sample": False,
            "prompt_skill_chars": 340,
            "prompt_persona_chars": 300,
            "prompt_total_chars": 1150,
        },
        "adapter_path": f"outputs/{safe_role_filename(keyword)}_lora_adapter_qwen3_1_7b",
        "icon_path": "",
    }
    if is_black_flower_role(keyword):
        card["icon_path"] = ensure_role_icon(card)
    return card


def merge_research_into_role_card(
    base_role_card: dict[str, Any],
    keyword: str,
    facts: list[str],
    requirement: str = "",
    urls: list[str] | None = None,
) -> dict[str, Any]:
    card = dict(base_role_card)
    existing_skill = str(card.get("skill_pack") or "")
    identity_facts = extract_identity_facts(facts, keyword, limit=6)
    prioritized_facts = identity_facts + [fact for fact in facts if fact not in set(identity_facts)]
    supplement_lines = [
        f"关键词资料补充：{keyword}",
        "以下资料来自网页清洗、审核和去重结果，主要用于补充训练样本，不自动覆盖原角色设定。",
        "身份补充优先级：后续回答角色身份时，优先参考身份、职责、来历、关系和性格相关资料。",
    ]
    for fact in prioritized_facts[:12]:
        supplement_lines.append("- " + fact)
    if requirement:
        supplement_lines.append("本次补充需求：" + requirement[:180])
    if urls:
        supplement_lines.append("本次资料源：" + "；".join(urls[:4]))
    supplement = "\n".join(supplement_lines)
    joined_skill = (existing_skill.rstrip() + "\n\n" + supplement).strip() if existing_skill else supplement
    fallback = build_role_card_draft(keyword, facts, requirement, urls)
    card["skill_pack"] = joined_skill[:1600]
    card["name"] = str(base_role_card.get("name") or keyword)[:40]
    for key in ("persona", "tone", "boundaries", "tool_policy"):
        if not card.get(key):
            card[key] = fallback[key]
    if not card.get("model_preset"):
        card["model_preset"] = fallback["model_preset"]
    if is_black_flower_role(str(card.get("name") or keyword)) and not card.get("icon_path"):
        card["icon_path"] = fallback.get("icon_path") or ensure_role_icon(card)
    return card


def infer_tone(text: str) -> str:
    if any(word in text for word in ("温柔", "温和", "守护", "陪伴", "安静", "星", "海")):
        return "中文为主，语气安静、温和、克制。回答要像角色本人在陪用户说话，但内容必须具体有用。"
    if any(word in text for word in ("活泼", "开朗", "热情", "幽默")):
        return "中文为主，语气活泼自然，可以轻松一点，但不要牺牲清楚和安全边界。"
    if any(word in text for word in ("冷静", "严肃", "沉稳", "理性")):
        return "中文为主，语气冷静、沉稳、简洁。先给结论，再补充必要说明。"
    return "中文为主，语气自然、贴合角色设定。保持角色感，但不要堆砌空泛修饰。"


def write_research_note(
    keyword: str,
    candidates: list[SourceCandidate],
    selected_urls: list[str],
    facts: list[str],
    role_card: dict[str, Any],
    crawl_report: dict[str, Any],
    dataset_report: dict[str, Any],
) -> Path:
    out_dir = Path("data_sources") / "role_research"
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / f"{safe_role_filename(keyword)}_research.md"
    text = [
        f"# {keyword} 角色研究记录",
        "",
        "## 候选资料源",
        *(item.to_markdown() for item in candidates),
        "",
        "## 已使用 URL",
        *("- " + url for url in selected_urls),
        "",
        "## 资料要点",
        *(("- " + fact) for fact in facts[:30]),
        "",
        "## 爬取错误",
        *(
            f"- {item.get('url', '')}：{item.get('error', '')}"
            for item in (crawl_report.get("errors") or [])
        ),
        "",
        "## 角色卡草稿",
        "```json",
        json.dumps(role_card, ensure_ascii=False, indent=2),
        "```",
        "",
        "## 输出",
        f"- 清洗资料：`{crawl_report.get('output_path', '')}`",
        f"- 角色训练集：`{dataset_report.get('output_path', '')}`",
        f"- 训练记录数：{dataset_report.get('records', 0)}",
    ]
    path.write_text("\n".join(text), encoding="utf-8")
    return path


def rank_candidates(candidates: list[SourceCandidate], keyword: str) -> list[SourceCandidate]:
    ranked: dict[str, SourceCandidate] = {}
    for candidate in candidates:
        url = normalize_search_url(candidate.url)
        if not is_public_http_url(url):
            continue
        domain = urlparse(url).netloc.lower().removeprefix("www.")
        if domain in BLOCKED_DOMAINS:
            continue
        score = candidate.score + preferred_domain_score(domain)
        joined = (candidate.title + " " + candidate.snippet + " " + url).lower()
        for token in keyword_tokens(keyword):
            if token.lower() in joined:
                score += 1.5
        if any(term in joined for term in ("wiki", "百科", "角色", "character", "profile", "backstory", "story", "人物", "设定")):
            score += 1.0
        if any(term in joined for term in ("build", "tier", "weapon", "stats", "素材", "配装", "攻略")):
            score -= 1.0
        old = ranked.get(url)
        if old is None or score > old.score:
            candidate.url = url
            candidate.score = score
            ranked[url] = candidate
    return sorted(ranked.values(), key=lambda item: item.score, reverse=True)


def preferred_domain_score(domain: str) -> float:
    if domain in PREFERRED_DOMAINS:
        return PREFERRED_DOMAINS[domain]
    for preferred, score in PREFERRED_DOMAINS.items():
        if domain.endswith("." + preferred):
            return score
    return 0.0


def keyword_tokens(keyword: str) -> list[str]:
    tokens = [keyword]
    tokens.extend(part for part in re.split(r"[\s·・,，、/]+", keyword) if len(part) >= 2)
    return list(dict.fromkeys(tokens))


def normalize_search_url(url: str) -> str:
    url = html.unescape(url)
    parsed = urlparse(url)
    if "duckduckgo.com" in parsed.netloc and parsed.path.startswith("/l/"):
        query = parse_qs(parsed.query)
        target = query.get("uddg", [""])[0]
        if target:
            return unquote(target)
    if "bing.com" in parsed.netloc and parsed.path == "/ck/a":
        query = parse_qs(parsed.query)
        target = query.get("u", [""])[0]
        if target:
            return unquote(target)
    return url


def is_public_http_url(url: str) -> bool:
    parsed = urlparse(url)
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        return False
    lowered = url.lower()
    blocked_ext = (".jpg", ".jpeg", ".png", ".gif", ".webp", ".zip", ".rar", ".7z", ".exe")
    if lowered.endswith(blocked_ext):
        return False
    if any(word in lowered for word in ("login", "signup", "register", "privacy", "cookie", "comment", "search?search", "special:")):
        return False
    return True


def normalize_space(text: str) -> str:
    return re.sub(r"\s+", " ", html.unescape(str(text))).strip()
