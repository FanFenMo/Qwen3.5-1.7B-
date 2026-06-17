"""Web crawling, cleaning, auditing, dedupe, and QLoRA JSONL export."""

from __future__ import annotations

import argparse
import hashlib
import html
import json
import re
from dataclasses import dataclass, field
from html.parser import HTMLParser
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

import requests


SKIP_TAGS = {
    "script",
    "style",
    "noscript",
    "svg",
    "canvas",
    "nav",
    "header",
    "footer",
    "aside",
    "form",
    "button",
}

BOILERPLATE_PATTERNS = [
    r"copyright",
    r"all rights reserved",
    r"©",
    r"版权所有",
    r"版权",
    r"备案号",
    r"隐私政策",
    r"用户协议",
    r"cookie",
    r"广告",
    r"赞助",
    r"目录",
    r"返回目录",
    r"table of contents",
    r"\bcontents\b",
    r"导航",
    r"jump to",
    r"page tools",
    r"page information",
    r"permalink",
    r"what links here",
    r"printable version",
    r"download as pdf",
    r"view source",
    r"edit source",
    r"external links",
    r"references",
    r"community content",
    r"fandom apps",
    r"explore properties",
    r"follow us",
    r"latest activity",
    r"comments",
    r"发表评论",
    r"相关帖子",
    r"最近更改",
    r"帮助",
    r"讨论",
    r"展开",
    r"折叠",
    r"编辑",
    r"分享",
    r"登录",
    r"注册",
    r"subscribe",
    r"newsletter",
    r"免责声明",
    r"转载",
    r"ascension materials",
    r"best weapon",
    r"best echo",
    r"best stats",
    r"echoes\s*\(",
    r"sonata effect",
    r"max level",
    r"weapon type",
    r"topological confinement",
    r"whisperin core",
    r"max resonance energy",
    r"shorekeeper build",
    r"stellar symphony",
    r"increase hp",
    r"concerto energy",
    r"resonance liberation",
    r"resonance skill",
    r"resonance chain",
    r"basic attack",
    r"intro skill",
    r"outro skill",
    r"forte circuit",
    r"attribute bonus",
    r"nearby party",
    r"on-field resonator",
    r"coordinated attack",
    r"recover[s]? hp",
    r"restore[s]? concerto",
    r"crit\.?",
    r"echo skill",
    r"party members",
    r"team members",
    r"healing bonus",
    r"spectro dmg",
    r"max hp",
    r"energy regen",
    r"\batk\b",
    r"time\(s\) every",
    r"same name cannot",
    r"fallacy of no return",
    r"rocksteady guardian",
    r"stonewall bracer",
    r"fission junrock",
]

IDENTITY_SUMMARY_TERMS = [
    "身份",
    "名字",
    "来自",
    "属于",
    "组织",
    "职责",
    "使命",
    "守护",
    "守护者",
    "陪伴",
    "关系",
    "性格",
    "背景",
    "来历",
    "经历",
    "存在",
    "意识",
    "情感",
    "shorekeeper",
    "black shores",
    "tethys",
    "rover",
    "guardian",
    "companion",
    "identity",
    "mission",
    "duty",
    "personality",
    "backstory",
]


@dataclass
class AuditDecision:
    ok: bool
    reasons: list[str] = field(default_factory=list)


@dataclass
class CrawlConfig:
    urls: list[str]
    output_path: Path
    role_name: str = "守岸人"
    max_pages: int = 20
    timeout: int = 20
    min_chunk_chars: int = 120
    chunk_chars: int = 900
    dedupe_threshold: float = 0.84
    audit_mode: str = "rules"
    user_agent: str = "QwenRoleBotCourseCrawler/1.0"


@dataclass
class CrawlPlan:
    role_name: str
    requirement: str
    urls: list[str]
    output_path: Path
    audit_mode: str
    keywords: list[str]
    keep_focus: list[str]
    reject_focus: list[str]
    plan_text: str
    max_pages: int = 20
    timeout: int = 20

    def to_config(self) -> CrawlConfig:
        return CrawlConfig(
            urls=self.urls,
            output_path=self.output_path,
            role_name=self.role_name,
            max_pages=self.max_pages,
            timeout=self.timeout,
            audit_mode=self.audit_mode,
        )

    def to_markdown(self) -> str:
        urls = "\n".join(f"- {url}" for url in self.urls) or "- 暂无 URL，需要先填写资料来源。"
        keywords = "、".join(self.keywords) if self.keywords else "暂无"
        keep = "\n".join(f"- {item}" for item in self.keep_focus)
        reject = "\n".join(f"- {item}" for item in self.reject_focus)
        return (
            f"# {self.role_name} 数据爬取计划\n\n"
            f"## 需求\n\n{self.requirement or '根据当前角色卡自动整理角色训练资料。'}\n\n"
            f"## 关键词\n\n{keywords}\n\n"
            f"## 保留重点\n\n{keep}\n\n"
            f"## 过滤重点\n\n{reject}\n\n"
            f"## URL\n\n{urls}\n\n"
            f"## 输出\n\n`{self.output_path}`\n\n"
            f"## 审核模式\n\n`{self.audit_mode}`\n\n"
            f"## 说明\n\n{self.plan_text}\n"
        )


class RoleCrawlerPlanner:
    def __init__(self, role_card: dict[str, Any], requirement: str = "") -> None:
        self.role_card = role_card
        self.requirement = requirement.strip()

    def build_plan(
        self,
        urls: list[str],
        output_path: Path,
        audit_mode: str = "rules",
        max_pages: int = 20,
        timeout: int = 20,
    ) -> CrawlPlan:
        role_name = str(self.role_card.get("name", "角色"))
        combined = "\n".join(
            str(self.role_card.get(key, ""))
            for key in ("name", "persona", "tone", "boundaries", "tool_policy", "skill_pack")
        )
        keywords = self._keywords(combined)
        keep_focus = self._keep_focus(role_name, combined)
        reject_focus = [
            "网页版权声明、页脚、目录、导航、广告、登录注册和隐私政策",
            "大段照搬的官方剧情、语音或受版权保护原文",
            "技能数值表、装备构筑表、重复标题和无关页面碎片",
            "密码、密钥、token、个人隐私和敏感信息",
        ]
        plan_text = (
            "程序会先抓取用户提供的 URL，再抽取正文、清洗网页杂质、做干净度审核和相似去重，"
            "最后把资料摘要化为 QLoRA 可读取的 messages JSONL。模型只参与规划/审核，真正联网和写文件由 Python 安全执行。"
        )
        return CrawlPlan(
            role_name=role_name,
            requirement=self.requirement,
            urls=urls,
            output_path=output_path,
            audit_mode=audit_mode,
            keywords=keywords,
            keep_focus=keep_focus,
            reject_focus=reject_focus,
            plan_text=plan_text,
            max_pages=max_pages,
            timeout=timeout,
        )

    def _keywords(self, text: str) -> list[str]:
        candidates = [
            "守岸人",
            "黑海岸",
            "Black Shores",
            "Tethys System",
            "星海",
            "信标",
            "潮汐",
            "QLoRA",
            "本地部署",
            "SQLite",
            "白名单工具",
        ]
        result = [item for item in candidates if item.lower() in text.lower() or item in self.requirement]
        if not result:
            result = [str(self.role_card.get("name", "角色")), "角色设定", "口吻", "安全边界"]
        return result[:10]

    def _keep_focus(self, role_name: str, text: str) -> list[str]:
        focus = [
            f"{role_name} 的身份、职责、性格和说话方式",
            "能转化为原创问答的事实摘要，而不是网页原文",
            "角色与本地项目、模型微调、数据清洗、安全工具相关的能力点",
        ]
        if "Tethys" in text or "黑海岸" in text:
            focus.append("黑海岸、Tethys System、星海、信标等设定要点")
        if "安全" in text or "白名单" in text:
            focus.append("危险操作拒绝与 Python 白名单安全层说明")
        return focus


class ReadableTextExtractor(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.skip_depth = 0
        self.parts: list[str] = []
        self.title_parts: list[str] = []
        self.in_title = False

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        tag = tag.lower()
        if tag in SKIP_TAGS:
            self.skip_depth += 1
        if tag == "title":
            self.in_title = True
        if tag in {"p", "div", "section", "article", "br", "li", "h1", "h2", "h3", "h4"}:
            self.parts.append("\n")

    def handle_endtag(self, tag: str) -> None:
        tag = tag.lower()
        if tag in SKIP_TAGS and self.skip_depth:
            self.skip_depth -= 1
        if tag == "title":
            self.in_title = False
        if tag in {"p", "div", "section", "article", "li", "h1", "h2", "h3", "h4"}:
            self.parts.append("\n")

    def handle_data(self, data: str) -> None:
        if self.skip_depth:
            return
        text = data.strip()
        if not text:
            return
        if self.in_title:
            self.title_parts.append(text)
            return
        self.parts.append(text)

    @property
    def title(self) -> str:
        return normalize_space(" ".join(self.title_parts))[:120]

    @property
    def text(self) -> str:
        return clean_text("\n".join(self.parts))


def normalize_space(text: str) -> str:
    return re.sub(r"\s+", " ", html.unescape(str(text))).strip()


def is_boilerplate_line(line: str) -> bool:
    normalized = line.strip().lower()
    if len(normalized) <= 1:
        return True
    if len(normalized) <= 12 and re.fullmatch(r"[\W_0-9a-zA-Z]+", normalized):
        return True
    ascii_chars = sum(1 for char in line if ord(char) < 128)
    ascii_ratio = ascii_chars / max(1, len(line))
    word_count = len(re.findall(r"[A-Za-z]+", line))
    has_sentence_mark = bool(re.search(r"[。！？.!?,，；;—]", line))
    if ascii_ratio > 0.8 and word_count <= 5 and not has_sentence_mark:
        keep_terms = ("shorekeeper", "black shores", "tethys")
        if not any(term in normalized for term in keep_terms):
            return True
    return any(re.search(pattern, normalized, re.IGNORECASE) for pattern in BOILERPLATE_PATTERNS)


def clean_text(raw_text: str) -> str:
    raw_text = html.unescape(raw_text)
    raw_text = raw_text.replace("\u00a0", " ").replace("\u200b", "")
    lines = []
    seen_short_lines: set[str] = set()
    for raw_line in raw_text.splitlines():
        line = normalize_space(raw_line)
        if not line or is_boilerplate_line(line):
            continue
        key = line.lower()
        if len(line) < 40:
            if key in seen_short_lines:
                continue
            seen_short_lines.add(key)
        lines.append(line)
    text = "\n".join(lines)
    text = re.sub(r"\n{3,}", "\n\n", text)
    text = re.sub(r"[ \t]{2,}", " ", text)
    return text.strip()


def fetch_html(url: str, timeout: int, user_agent: str) -> str:
    response = requests.get(url, timeout=timeout, headers={"User-Agent": user_agent})
    response.raise_for_status()
    content_type = response.headers.get("content-type", "")
    if "html" not in content_type and "text" not in content_type and content_type:
        raise ValueError(f"非文本页面，跳过：{content_type}")
    if response.encoding and response.encoding.lower() in {"iso-8859-1", "latin-1"}:
        response.encoding = response.apparent_encoding or "utf-8"
    return response.text


def extract_page(url: str, html_text: str) -> dict[str, str]:
    parser = ReadableTextExtractor()
    parser.feed(html_text)
    return {"url": url, "title": parser.title or urlparse(url).netloc, "text": parser.text}


def chunk_text(text: str, chunk_chars: int, min_chunk_chars: int) -> list[str]:
    paragraphs = [item.strip() for item in re.split(r"\n{1,2}", text) if item.strip()]
    chunks: list[str] = []
    current = ""
    for paragraph in paragraphs:
        if len(current) + len(paragraph) + 1 <= chunk_chars:
            current = f"{current}\n{paragraph}".strip()
            continue
        if len(current) >= min_chunk_chars:
            chunks.append(current)
        current = paragraph
    if len(current) >= min_chunk_chars:
        chunks.append(current)
    return chunks


class ContentAuditor:
    def __init__(self, mode: str = "rules") -> None:
        self.mode = mode
        self._llm = None

    def audit(self, text: str) -> AuditDecision:
        reasons: list[str] = []
        if len(text.strip()) < 80:
            reasons.append("文本太短")
        boilerplate_hits = sum(1 for pattern in BOILERPLATE_PATTERNS if re.search(pattern, text, re.IGNORECASE))
        if boilerplate_hits >= 3:
            reasons.append("疑似仍包含版权、目录或页面杂质")
        if re.search(r"(password|token|api[_-]?key|密码|密钥)", text, re.IGNORECASE):
            reasons.append("疑似包含敏感信息")
        if text.count("http") >= 8:
            reasons.append("链接密度过高")
        decision = AuditDecision(not reasons, reasons)
        if decision.ok and self.mode == "hybrid":
            return self._audit_with_local_ai(text)
        return decision

    def _audit_with_local_ai(self, text: str) -> AuditDecision:
        try:
            from .llm_core import LocalLLM

            if self._llm is None:
                self._llm = LocalLLM(max_new_tokens=32)
            role_card = {
                "name": "数据清洁审核员",
                "persona": "你负责判断网页资料是否适合进入角色微调数据集。",
                "tone": "只输出 PASS 或 REJECT，后面可以跟一个很短理由。",
                "boundaries": "拒绝明显包含版权声明、目录导航、广告、隐私信息、敏感信息或无关页面碎片的文本。",
                "tool_policy": "不调用工具。",
                "skill_pack": "审核标准：事实信息清楚、没有页面杂质、没有大段版权声明、没有明显敏感信息。",
                "model_preset": json.dumps({"max_new_tokens": 32, "recent_context_messages": 0, "do_sample": False}),
            }
            prompt = "判断下面文本是否干净，适合进入 QLoRA 训练集。只回答 PASS 或 REJECT：\n" + text[:700]
            result = self._llm.chat(prompt, role_card, [])
            reply = result.text.strip().upper()
            if reply.startswith("REJECT"):
                return AuditDecision(False, ["本地 AI 审核拒绝：" + result.text[:80]])
        except Exception:
            return AuditDecision(True, ["AI 审核不可用，已使用规则审核通过"])
        return AuditDecision(True, ["本地 AI 审核通过"])


def fingerprint(text: str) -> str:
    normalized = re.sub(r"\W+", "", text.lower())
    return hashlib.sha1(normalized.encode("utf-8")).hexdigest()


def shingles(text: str, width: int = 8) -> set[str]:
    normalized = re.sub(r"\s+", "", text.lower())
    if len(normalized) <= width:
        return {normalized}
    return {normalized[index : index + width] for index in range(0, len(normalized) - width + 1, 3)}


def jaccard(left: set[str], right: set[str]) -> float:
    if not left or not right:
        return 0.0
    return len(left & right) / len(left | right)


def dedupe_chunks(chunks: list[dict[str, str]], threshold: float) -> list[dict[str, str]]:
    seen_hashes: set[str] = set()
    seen_shingles: list[set[str]] = []
    kept: list[dict[str, str]] = []
    for item in chunks:
        text = item["text"]
        exact = fingerprint(text)
        if exact in seen_hashes:
            continue
        current_shingles = shingles(text)
        if any(jaccard(current_shingles, old) >= threshold for old in seen_shingles):
            continue
        seen_hashes.add(exact)
        seen_shingles.append(current_shingles)
        kept.append(item)
    return kept


def summarize_as_training_answer(text: str, role_name: str) -> str:
    sentences = re.split(r"\n+|(?<=[。！？.!?])\s*", text)
    candidates: list[tuple[int, int, str]] = []
    seen: set[str] = set()
    for index, sentence in enumerate(sentences):
        sentence = normalize_space(sentence).strip(" -•\t")
        if len(sentence) < 12 or is_boilerplate_line(sentence):
            continue
        key = sentence[:42]
        if key in seen:
            continue
        seen.add(key)
        candidates.append((summary_sentence_score(sentence, role_name), -index, sentence))
    candidates.sort(reverse=True)
    useful = [item[2] for item in candidates[:5]]
    if not useful:
        useful = [normalize_space(text)[:260]]
    bullets = "\n".join(f"- {item}" for item in useful)
    return f"这是给“{role_name}”角色训练使用的资料要点，已做摘要化处理，避免直接照搬网页原文：\n{bullets}"


def summary_sentence_score(sentence: str, role_name: str) -> int:
    lowered = sentence.lower()
    score = 0
    if role_name and role_name.lower() in lowered:
        score += 5
    for term in IDENTITY_SUMMARY_TERMS:
        if term.lower() in lowered:
            score += 2 if len(term) >= 4 else 1
    if re.search(r"(是|作为|担任|被称为|created|known as|serves as)", lowered):
        score += 2
    if any(term in lowered for term in ("build", "weapon", "stats", "材料", "素材", "配装", "攻略", "推荐", "声骸", "暴击", "伤害")):
        score -= 2
    return score


def build_sft_record(chunk: dict[str, str], role_name: str) -> dict[str, Any]:
    source = chunk.get("url", "")
    title = chunk.get("title", "")
    text = chunk["text"]
    return {
        "messages": [
            {
                "role": "system",
                "content": (
                    f"你是{role_name}角色数据整理助手。你只根据干净资料生成原创训练回答，"
                    "不要复制网页版权、目录、导航和无关页面信息。"
                ),
            },
            {
                "role": "user",
                "content": f"请把下面资料整理成适合角色微调的事实要点。\n来源标题：{title}\n来源链接：{source}\n资料：\n{text}",
            },
            {"role": "assistant", "content": summarize_as_training_answer(text, role_name)},
        ],
        "meta": {"source": source, "title": title, "chars": len(text)},
    }


def crawl_clean_export(config: CrawlConfig) -> dict[str, Any]:
    auditor = ContentAuditor(config.audit_mode)
    raw_chunks: list[dict[str, str]] = []
    errors: list[dict[str, str]] = []

    for url in config.urls[: config.max_pages]:
        try:
            page = extract_page(url, fetch_html(url, config.timeout, config.user_agent))
            for chunk in chunk_text(page["text"], config.chunk_chars, config.min_chunk_chars):
                decision = auditor.audit(chunk)
                if decision.ok:
                    raw_chunks.append({"url": page["url"], "title": page["title"], "text": chunk})
        except Exception as exc:
            errors.append({"url": url, "error": str(exc)})

    clean_chunks = dedupe_chunks(raw_chunks, config.dedupe_threshold)
    records = [build_sft_record(chunk, config.role_name) for chunk in clean_chunks]
    config.output_path.parent.mkdir(parents=True, exist_ok=True)
    with config.output_path.open("w", encoding="utf-8") as file:
        for record in records:
            file.write(json.dumps(record, ensure_ascii=False) + "\n")

    report = {
        "urls": len(config.urls[: config.max_pages]),
        "raw_chunks": len(raw_chunks),
        "clean_chunks": len(clean_chunks),
        "records": len(records),
        "output_path": str(config.output_path),
        "errors": errors,
    }
    return report


def load_urls_from_file(path: Path) -> list[str]:
    urls = []
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line and not line.startswith("#"):
            urls.append(line)
    return urls


def safe_role_filename(role_name: str) -> str:
    slug = re.sub(r"[^\w\u4e00-\u9fff]+", "_", role_name, flags=re.UNICODE).strip("_")
    return slug or "role"


def default_output_path(role_name: str) -> Path:
    return Path("datasets") / f"{safe_role_filename(role_name)}_crawled_clean.jsonl"


def discover_crawl_candidates(
    keyword: str,
    requirement: str = "",
    seed_urls: list[str] | None = None,
    max_sources: int = 10,
    timeout: int = 20,
    search_web: bool = True,
) -> list[Any]:
    from .role_research import RoleSourceDiscoverer

    keyword = keyword.strip()
    if not keyword:
        return []
    candidates = RoleSourceDiscoverer(timeout=timeout).discover(
        keyword,
        requirement=requirement,
        seed_urls=seed_urls or [],
        search_web=search_web,
    )
    return candidates[:max_sources]


def discover_crawl_urls(
    keyword: str,
    requirement: str = "",
    seed_urls: list[str] | None = None,
    max_sources: int = 10,
    timeout: int = 20,
    search_web: bool = True,
) -> list[str]:
    return [
        candidate.url
        for candidate in discover_crawl_candidates(
            keyword,
            requirement=requirement,
            seed_urls=seed_urls,
            max_sources=max_sources,
            timeout=timeout,
            search_web=search_web,
        )
    ]


def load_role_card_by_name(role_name: str) -> dict[str, Any]:
    from .app_paths import ensure_runtime_dirs
    from .db import Database
    from .role_cards import RoleCardService

    paths = ensure_runtime_dirs()
    db = Database(paths.db_path)
    db.initialize()
    role_service = RoleCardService(db)
    role_service.ensure_defaults()
    for card in role_service.list_cards():
        if card["name"] == role_name:
            return card
    raise ValueError(f"没有找到角色卡：{role_name}")


def default_url_file_for_role(role_name: str) -> Path | None:
    role_key = safe_role_filename(role_name).lower()
    candidates = [
        Path("config") / f"crawler_sources_{role_key}.txt",
    ]
    if role_name == "守岸人":
        candidates.append(Path("config") / "crawler_sources_shorekeeper.txt")
    for candidate in candidates:
        if candidate.exists():
            return candidate
    return None


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Crawl, clean, audit, dedupe, and export QLoRA JSONL.")
    parser.add_argument("--url", action="append", default=[], help="URL to crawl. Can be passed more than once.")
    parser.add_argument("--url-file", type=Path, help="Text file with one URL per line.")
    parser.add_argument("--keyword", help="If URLs are empty, discover public crawl sources by keyword.")
    parser.add_argument("--no-search", action="store_true", help="Only use known/manual candidate URLs when discovering by keyword.")
    parser.add_argument("--discover-only", action="store_true", help="Only print discovered candidate URLs.")
    parser.add_argument("--output", type=Path)
    parser.add_argument("--role-name", default="守岸人")
    parser.add_argument("--role-card", help="Read persona, skill pack, and preset from a saved role card.")
    parser.add_argument("--requirement", default="", help="Free-form crawling requirement for this role dataset.")
    parser.add_argument("--plan-only", action="store_true", help="Only print the role-driven crawling plan.")
    parser.add_argument("--max-sources", type=int, default=10)
    parser.add_argument("--max-pages", type=int, default=20)
    parser.add_argument("--timeout", type=int, default=20)
    parser.add_argument("--audit-mode", choices=["rules", "hybrid"], default="rules")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    role_card = load_role_card_by_name(args.role_card) if args.role_card else {"name": args.role_name}
    role_name = str(role_card.get("name") or args.role_name)
    output_path = args.output or default_output_path(role_name)
    urls = list(args.url)
    if args.url_file:
        urls.extend(load_urls_from_file(args.url_file))
    elif not urls:
        default_file = default_url_file_for_role(role_name)
        if default_file:
            urls.extend(load_urls_from_file(default_file))
    if args.discover_only:
        keyword = args.keyword or role_name
        candidates = discover_crawl_candidates(
            keyword,
            requirement=args.requirement,
            seed_urls=urls,
            max_sources=args.max_sources,
            timeout=args.timeout,
            search_web=not args.no_search,
        )
        for item in candidates:
            print(item.to_markdown())
        return 0
    if not urls and args.keyword:
        urls.extend(
            discover_crawl_urls(
                args.keyword,
                requirement=args.requirement,
                max_sources=args.max_sources,
                timeout=args.timeout,
                search_web=not args.no_search,
            )
        )

    plan = RoleCrawlerPlanner(role_card, args.requirement).build_plan(
        urls=urls,
        output_path=output_path,
        audit_mode=args.audit_mode,
        max_pages=args.max_pages,
        timeout=args.timeout,
    )

    if args.plan_only:
        print(plan.to_markdown())
        return 0

    if not urls:
        raise SystemExit("请通过 --url、--url-file 或 --keyword 提供资料来源。")
    report = crawl_clean_export(plan.to_config())
    report["plan"] = plan.to_markdown()
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
