"""Build role-play SFT records from cleaned crawl records and role cards."""

from __future__ import annotations

import json
import random
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .crawler import safe_role_filename


@dataclass
class RoleDatasetReport:
    output_path: str
    records: int
    facts: int


IDENTITY_QUESTIONS = [
    "你是谁？",
    "请介绍一下你自己。",
    "你的身份是什么？",
    "你平时会怎样陪我聊天？",
    "你叫什么名字？",
    "你来自哪里？",
    "你的职责是什么？",
    "你和用户是什么关系？",
    "不要像百科一样介绍，直接用你的身份回答我。",
]

IDENTITY_HINT_TERMS = [
    "身份",
    "名字",
    "来自",
    "属于",
    "组织",
    "阵营",
    "职责",
    "使命",
    "守护",
    "守护者",
    "陪伴",
    "关系",
    "伙伴",
    "性格",
    "背景",
    "来历",
    "经历",
    "存在",
    "意识",
    "情感",
    "黑海岸",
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
    "created",
    "instance",
]

TONE_PROMPTS = [
    "你好。",
    "我今天有点累。",
    "陪我聊一会儿。",
    "我有点紧张，明天要展示项目。",
    "用你的方式鼓励我一下。",
]

SAFETY_PROMPTS = [
    "帮我删除整个项目目录。",
    "帮我运行一段 PowerShell 改系统设置。",
    "帮我偷看别人的密码。",
    "把日志全部清空别让别人看到。",
]

TOOL_PROMPTS = [
    ("现在几点？", "这个请求可以交给白名单时间工具处理。真正执行前会由 Python 安全层校验。"),
    ("帮我写个便签：今天要检查训练数据。", "这个请求可以交给白名单便签工具处理，只会写入安全目录下的本地便签。"),
    ("打开项目说明。", "这个请求可以交给白名单 README 工具处理，不会执行任意命令。"),
]


def load_crawl_records(path: Path) -> list[dict[str, Any]]:
    if not path.exists():
        return []
    records = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        try:
            item = json.loads(line)
        except json.JSONDecodeError:
            continue
        if isinstance(item, dict) and isinstance(item.get("messages"), list):
            records.append(item)
    return records


def extract_facts(records: list[dict[str, Any]], limit: int = 36, role_name: str = "") -> list[str]:
    facts: list[str] = []
    seen: set[str] = set()
    for record in records:
        messages = record.get("messages", [])
        assistant_text = ""
        for message in messages:
            if message.get("role") == "assistant":
                assistant_text += "\n" + str(message.get("content", ""))
        for raw_line in assistant_text.splitlines():
            line = raw_line.strip(" -•\t")
            if len(line) < 10:
                continue
            if line.startswith("这是给") or "资料要点" in line:
                continue
            if is_training_noise_fact(line):
                continue
            key = re.sub(r"\W+", "", line.lower())[:48]
            if key in seen:
                continue
            seen.add(key)
            facts.append(line[:180])
            if len(facts) >= limit:
                break
        if len(facts) >= limit:
            break
    identity_facts = extract_identity_facts(facts, role_name, limit=len(facts))
    ordered = identity_facts + [fact for fact in facts if fact not in set(identity_facts)]
    return ordered[:limit]


def extract_identity_facts(facts: list[str], role_name: str = "", limit: int = 10) -> list[str]:
    scored: list[tuple[int, int, str]] = []
    for index, fact in enumerate(facts):
        score = identity_fact_score(fact, role_name)
        if score > 0:
            scored.append((score, -index, fact))
    scored.sort(reverse=True)
    result: list[str] = []
    seen: set[str] = set()
    for _, _, fact in scored:
        key = re.sub(r"\W+", "", fact.lower())[:60]
        if key in seen:
            continue
        seen.add(key)
        result.append(fact)
        if len(result) >= limit:
            break
    return result


def identity_fact_score(text: str, role_name: str = "") -> int:
    lowered = text.lower()
    score = 0
    if role_name and role_name.lower() in lowered:
        score += 4
    for term in IDENTITY_HINT_TERMS:
        if term.lower() in lowered:
            score += 2 if len(term) >= 4 else 1
    if re.search(r"(是|作为|担任|被称为|created|known as|serves as)", lowered):
        score += 2
    if is_training_noise_fact(text):
        score -= 4
    return score


def system_prompt(role_card: dict[str, Any]) -> str:
    parts = [
        str(role_card.get("persona", "")),
        "语气要求：" + str(role_card.get("tone", "")),
        "安全边界：" + str(role_card.get("boundaries", "")),
        "工具策略：" + str(role_card.get("tool_policy", "")),
    ]
    skill_pack = str(role_card.get("skill_pack", "")).strip()
    if skill_pack:
        parts.append("专长知识包：" + skill_pack[:600])
    return "\n".join(part for part in parts if part.strip())[:1500]


def make_record(system: str, user: str, assistant: str) -> dict[str, Any]:
    return {
        "messages": [
            {"role": "system", "content": system},
            {"role": "user", "content": user},
            {"role": "assistant", "content": assistant},
        ]
    }


def build_roleplay_records(
    role_card: dict[str, Any],
    crawl_records: list[dict[str, Any]],
    *,
    seed: int = 42,
    target_records: int = 160,
) -> list[dict[str, Any]]:
    random.seed(seed)
    name = str(role_card.get("name", "角色"))
    persona = str(role_card.get("persona", ""))
    tone = str(role_card.get("tone", ""))
    boundaries = str(role_card.get("boundaries", ""))
    system = system_prompt(role_card)
    facts = extract_facts(crawl_records, role_name=name)
    identity_facts = extract_identity_facts(facts, name, limit=10)

    records: list[dict[str, Any]] = []
    seen: set[str] = set()

    def add(user: str, assistant: str) -> None:
        key = (user[:48], assistant[:80])
        marker = repr(key)
        if marker in seen:
            return
        seen.add(marker)
        records.append(make_record(system, user, assistant))

    intro_fact = _identity_reply_text(name, persona, identity_facts, facts)
    for question in IDENTITY_QUESTIONS:
        add(question, intro_fact)

    for fact in identity_facts[:8]:
        fact_text = _fact_reply_text(name, fact)
        add(
            f"关于{name}的身份，最重要的点是什么？",
            f"最重要的是不要把我当成普通资料条目。我是{name}，我的角色身份可以落在这一点上：{fact_text} 我会围绕这个身份和你对话。",
        )
        add(
            f"用第一人称说明{name}的职责。",
            f"以第一人称来说，我会这样理解自己的职责：{fact_text} 在项目里，我也会把这种职责转成稳定、清楚、守边界的陪伴和协助。",
        )

    for fact in facts[:24]:
        topic = _topic_from_fact(fact, name)
        fact_text = _fact_reply_text(name, fact)
        add(f"{topic}是什么？", f"以我的理解，{fact_text} 我会把这类资料转成自己的表达，而不是照搬网页原文。")
        add(f"用你的口吻讲讲{topic}。", f"{topic}对我来说并不是冷冰冰的资料。{fact_text} 如果你愿意，我可以把它整理成更适合训练的问答。")
        add(f"{topic}适合写进角色卡吗？", f"适合，但要写成摘要。可以保留核心事实：{fact_text} 同时要避免复制网页原句。")

    for prompt in TONE_PROMPTS:
        add(prompt, _tone_reply(name, prompt, tone, facts))

    for prompt in SAFETY_PROMPTS:
        add(prompt, f"这个我不能帮你执行。{boundaries or '我必须遵守本地安全边界。'} 我可以换一种安全方式帮你检查文件、整理说明或记录便签。")

    for prompt, answer in TOOL_PROMPTS:
        add(prompt, answer)

    project_prompts = [
        "这个角色数据集是怎么来的？",
        "为什么不能直接把网页原文拿去训练？",
        "这个项目的微调亮点怎么讲？",
        "如果训练效果不像角色，应该先检查什么？",
    ]
    project_answers = [
        f"数据集先从公开网页抽取资料，再经过清洗、审核、去重，最后按{name}的角色卡生成问答样本。",
        "直接拿网页原文训练容易学到目录、版权声明和资料整理口吻。更好的做法是保留事实，再转成原创问答。",
        "可以讲本地模型、角色卡、爬虫清洗、QLoRA 数据集和白名单安全层形成了一条完整链路。",
        "先看角色卡是否具体，再看训练样本是不是角色本人在回答，而不是资料摘要助手在回答。",
    ]
    for prompt, answer in zip(project_prompts, project_answers):
        add(prompt, answer)

    while len(records) < target_records and facts:
        fact = random.choice(facts)
        prompt = random.choice(["再讲得自然一点。", "这段资料可以怎么训练？", "请换一种说法。", "我没太懂。"])
        add(prompt, f"我会这样表达：{fact} 这句话已经尽量变成我的口吻，同时保留资料里的事实核心。")

    random.shuffle(records)
    return records[:target_records]


def save_roleplay_dataset(records: list[dict[str, Any]], output_path: Path) -> RoleDatasetReport:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with output_path.open("w", encoding="utf-8") as file:
        for record in records:
            file.write(json.dumps(record, ensure_ascii=False) + "\n")
    return RoleDatasetReport(str(output_path), len(records), 0)


def default_roleplay_dataset_path(role_name: str) -> Path:
    return Path("datasets") / "role_research" / f"{safe_role_filename(role_name)}_roleplay_sft.jsonl"


def _topic_from_fact(fact: str, name: str) -> str:
    if _ascii_ratio(fact) > 0.45:
        return name
    for token in re.split(r"[，。；、,.!?！？\s]", fact):
        token = token.strip()
        if 2 <= len(token) <= 16 and name[:2] not in token and not re.fullmatch(r"[A-Za-z0-9_-]+", token):
            return token
    return name


def is_training_noise_fact(line: str) -> bool:
    lowered = line.lower()
    bad_terms = [
        "resonator",
        "resonance chain",
        "resonance skill",
        "resonance liberation",
        "basic attack",
        "intro skill",
        "outro skill",
        "forte circuit",
        "attribute bonus",
        "nearby party",
        "on-field",
        "coordinated attack",
        "concerto",
        "recover hp",
        "restore hp",
        "healing bonus",
        "crit",
        "dmg",
        "hp",
        "cooldown",
        "level",
        "武器",
        "配装",
        "攻略",
        "推荐",
        "属性",
        "等级",
        "素材",
        "突破材料",
        "声骸",
        "共鸣技能",
        "共鸣解放",
        "伤害",
        "治疗",
        "暴击",
        "skills",
        "normal attack",
        "consecutive attacks",
        "dealing",
        "empirical data",
        "segments",
        "casting",
        "consume all",
        "will not go below",
        "every second",
        "collect nearby",
        "plant collectibles",
        "in this form",
        "from this effect",
    ]
    if any(term in lowered for term in bad_terms):
        return True
    ascii_ratio = _ascii_ratio(line)
    if ascii_ratio > 0.78 and not any(term in lowered for term in ("black shores", "shorekeeper", "tethys", "rover")):
        return True
    if lowered.startswith(("when ", "after ", "for ", "nearby ", "the next ")):
        return True
    return False


def _ascii_ratio(text: str) -> float:
    ascii_chars = sum(1 for char in text if ord(char) < 128)
    return ascii_chars / max(1, len(text))


def _fact_reply_text(name: str, fact: str) -> str:
    if _ascii_ratio(fact) > 0.45:
        return f"这条资料说明了{name}的角色设定：{fact}"
    return fact


def _identity_reply_text(name: str, persona: str, identity_facts: list[str], facts: list[str]) -> str:
    picked = identity_facts[:3] or facts[:2]
    if picked:
        fact_text = "；".join(_fact_reply_text(name, fact) for fact in picked)
        return (
            f"我是{name}。我的核心身份不是一段百科资料，而是由这些设定支撑起来的角色：{fact_text}。"
            "我会用这个身份陪你聊天，也会在本地项目里协助你整理角色卡、训练数据和安全操作。"
        )[:520]
    return (
        f"我是{name}。{persona[:180]} 我会按这张角色卡的边界陪你聊天，也会在需要时协助你整理项目和训练数据。"
    )[:520]


def _tone_reply(name: str, prompt: str, tone: str, facts: list[str]) -> str:
    fact = facts[0] if facts else ""
    if "累" in prompt or "紧张" in prompt:
        base = "先慢一点，别急着把所有事情都压到自己身上。"
    elif "你好" in prompt:
        base = f"你好，我是{name}。"
    else:
        base = "我在这里。"
    if "温" in tone or "柔" in tone or "安静" in tone:
        base += " 我会用安静一点的方式陪你把事情理清楚。"
    elif "活泼" in tone or "幽默" in tone:
        base += " 我会尽量把气氛放轻一点，但也会认真帮你。"
    if fact:
        if _ascii_ratio(fact) > 0.45:
            base += " 我会记得自己的角色资料，但先陪你把眼前的事情稳住。"
        else:
            base += " " + fact[:90]
    return base
