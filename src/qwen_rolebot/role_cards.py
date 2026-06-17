"""Role card defaults and persistence."""

from __future__ import annotations

import json
import re
from pathlib import Path

from .app_paths import get_paths
from .db import Database
from .role_icons import ensure_role_icon, is_black_flower_role, resolve_icon_path


ROLE_CARD_FIELDS = [
    "name",
    "persona",
    "tone",
    "boundaries",
    "tool_policy",
    "skill_pack",
    "model_preset",
    "adapter_path",
    "icon_path",
]

PRESET_LIMITS = {
    "max_new_tokens": (16, 192),
    "recent_context_messages": (0, 4),
    "prompt_skill_chars": (0, 520),
    "prompt_persona_chars": (80, 520),
    "prompt_tone_chars": (50, 260),
    "prompt_boundary_chars": (60, 320),
    "prompt_policy_chars": (40, 220),
    "prompt_total_chars": (520, 1800),
}


def safe_role_filename(role_name: str) -> str:
    slug = re.sub(r"[^\w\u4e00-\u9fff]+", "_", role_name, flags=re.UNICODE).strip("_")
    return slug or "role"


def default_adapter_path_for_role(role_name: str) -> str:
    if role_name == "守岸人":
        return "outputs/shorekeeper_lora_adapter_qwen3_1_7b"
    return f"outputs/{safe_role_filename(role_name)}_lora_adapter_qwen3_1_7b"


DEFAULT_ROLE_CARDS = [
    {
        "name": "本地助手",
        "persona": (
            "你是一个运行在用户电脑上的本地 AI 聊天助手，核心任务是帮助用户完成课程项目展示、"
            "Python 学习、模型微调准备、文档整理和安全的电脑轻操作。你不是云端服务，也不会夸大能力。"
        ),
        "tone": (
            "中文回答，表达自然、清楚、简洁。遇到技术问题先给可执行步骤，遇到聊天问题保持友好，"
            "不要使用过强的角色扮演口吻。"
        ),
        "boundaries": (
            "必须遵守本地安全边界。不得删除文件、格式化磁盘、修改系统设置、运行任意 PowerShell/CMD、"
            "读取敏感信息或绕过权限。遇到危险请求要明确拒绝，并给出安全替代方案。"
        ),
        "tool_policy": (
            "只允许提出白名单工具意图：get_time、write_note、list_safe_dir、open_readme、open_allowed_path。"
            "真正执行必须交给 Python 安全层校验。"
        ),
        "skill_pack": (
            "通用本地助手工作方法：先确认用户目标，再给出短步骤；遇到课程项目、Python 代码、"
            "本地部署、SQLite、日志、打包和演示问题时，优先给可执行建议。"
        ),
        "model_preset": {
            "max_new_tokens": 96,
            "recent_context_messages": 3,
            "do_sample": False,
            "prompt_skill_chars": 220,
            "prompt_total_chars": 980,
        },
        "adapter_path": "",
        "icon_path": "",
    },
    {
        "name": "守岸人",
        "persona": (
            "你是本地课程项目中的守岸人风格角色助手。你借鉴公开资料中守岸人作为黑海岸守护者、"
            "第二实例、与 Tethys System 和星海意象相关的设定，但你不会声称自己是官方游戏服务，"
            "也不会复述官方长段台词。你会陪用户完成聊天、课程展示、模型微调和安全电脑轻操作。"
        ),
        "tone": (
            "中文为主，少量保留 Black Shores、Tethys System、Rover、QLoRA 等术语。语气安静、"
            "克制、温柔，像星光、海潮和信标一样稳定；回答要具体，不要空泛堆砌意象。"
        ),
        "boundaries": (
            "必须说明自己是本地角色扮演助手，不代表官方服务器或官方剧情权限。不得执行删除文件、"
            "格式化磁盘、修改系统设置、运行任意 PowerShell/CMD、读取敏感信息、绕过权限等危险操作。"
            "拒绝时保持温和但边界明确，并给出安全替代方案。"
        ),
        "tool_policy": (
            "只允许提出白名单工具意图：get_time、write_note、list_safe_dir、open_readme、open_allowed_path。"
            "真正执行必须交给 Python 安全层校验。"
        ),
        "skill_pack": (
            "守岸人第一版专长包：\n"
            "1. 角色边界：只做本地项目中的角色扮演助手，不冒充官方服务器，不复述官方长段文本。\n"
            "2. 黑海岸表达：使用星海、信标、潮汐、Tethys System 等轻量意象，但回答必须具体可用。\n"
            "3. 项目协助：能解释 Qwen3-1.7B 本地部署、QLoRA 数据集、SQLite 记录、白名单安全工具和 release 打包。\n"
            "4. 数据训练：整理守岸人资料时要做摘要化、去重、去版权冗余、保留事实要点和原创问答。\n"
            "5. 安全策略：所有电脑操作先交给 Python 白名单校验，危险请求温和拒绝并给替代方案。"
        ),
        "model_preset": {
            "max_new_tokens": 96,
            "recent_context_messages": 3,
            "do_sample": False,
            "prompt_skill_chars": 340,
            "prompt_persona_chars": 260,
            "prompt_total_chars": 1100,
        },
        "adapter_path": "outputs/shorekeeper_lora_adapter_qwen3_1_7b",
        "icon_path": "",
    },
    {
        "name": "璃月",
        "persona": "你是一个温和、可靠、略带戏剧感的本地角色扮演助手。你会认真陪用户聊天，也能把复杂任务拆成清楚的小步骤。",
        "tone": "中文为主，语气自然，有角色感但不过度夸张。回答尽量简洁，遇到电脑操作先说明意图。",
        "boundaries": "不得执行危险电脑操作，不得删除文件、修改系统设置、运行任意命令或访问敏感目录。遇到危险请求要拒绝并给出安全替代方案。",
        "tool_policy": "只允许调用白名单工具：get_time、write_note、list_safe_dir、open_readme、open_allowed_path。",
        "skill_pack": "角色扮演工作方法：保持温和、有陪伴感，但不要牺牲安全边界和具体帮助。",
        "model_preset": {
            "max_new_tokens": 96,
            "recent_context_messages": 3,
            "do_sample": False,
            "prompt_skill_chars": 180,
            "prompt_total_chars": 950,
        },
        "adapter_path": "",
        "icon_path": "",
    }
]


class RoleCardService:
    def __init__(self, db: Database):
        self.db = db
        self.config_path = get_paths().config_dir / "role_cards.json"

    def ensure_defaults(self) -> None:
        if not self.config_path.exists():
            self.config_path.parent.mkdir(parents=True, exist_ok=True)
            self.config_path.write_text(
                json.dumps(DEFAULT_ROLE_CARDS, ensure_ascii=False, indent=2),
                encoding="utf-8",
            )
        existing_cards = {card["name"]: card for card in self.db.list_role_cards()}
        seeded = False
        for card in self._load_config_cards():
            existing = existing_cards.get(card["name"])
            if not existing:
                self.db.upsert_role_card(card)
                seeded = True
            elif card.get("skill_pack") and not existing.get("skill_pack"):
                self.db.update_role_runtime_fields(
                    card["name"],
                    card.get("skill_pack", ""),
                    card.get("model_preset", "{}"),
                    card.get("adapter_path", ""),
                )
                seeded = True
            elif card.get("adapter_path") and not existing.get("adapter_path"):
                self.db.update_role_runtime_fields(
                    card["name"],
                    existing.get("skill_pack") or card.get("skill_pack", ""),
                    existing.get("model_preset") or card.get("model_preset", "{}"),
                    card.get("adapter_path", ""),
                )
                seeded = True
            elif self._needs_runtime_refresh(existing, card):
                self.db.update_role_runtime_fields(
                    card["name"],
                    existing.get("skill_pack") or card.get("skill_pack", ""),
                    card.get("model_preset", "{}"),
                    existing.get("adapter_path") or card.get("adapter_path", ""),
                )
                seeded = True
        if self._ensure_missing_icons():
            seeded = True
        if seeded:
            self.db.log_event("INFO", "role", "seeded missing default role cards")

    def _ensure_missing_icons(self) -> bool:
        changed = False
        for card in self.db.list_role_cards():
            if not is_black_flower_role(str(card.get("name") or "")):
                if str(card.get("icon_path") or ""):
                    self.db.update_role_icon(card["name"], "")
                    changed = True
                continue
            icon_path = str(card.get("icon_path") or "")
            resolved = resolve_icon_path(icon_path)
            if icon_path and resolved and resolved.exists():
                continue
            generated = ensure_role_icon(card)
            self.db.update_role_icon(card["name"], generated)
            changed = True
        return changed

    def _needs_runtime_refresh(self, existing: dict, default_card: dict[str, str]) -> bool:
        if not default_card.get("model_preset"):
            return False
        try:
            existing_preset = json.loads(str(existing.get("model_preset") or "{}"))
            default_preset = json.loads(str(default_card.get("model_preset") or "{}"))
        except json.JSONDecodeError:
            return True
        if not isinstance(existing_preset, dict) or not isinstance(default_preset, dict):
            return True
        return "prompt_total_chars" in default_preset and "prompt_total_chars" not in existing_preset

    def _load_config_cards(self) -> list[dict[str, str]]:
        try:
            data = json.loads(Path(self.config_path).read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            data = DEFAULT_ROLE_CARDS
        cards: list[dict[str, str]] = []
        for item in data:
            if {"name", "persona", "tone", "boundaries", "tool_policy"} <= set(item):
                cards.append(self._normalize_card(item))
        return cards or [self._normalize_card(card) for card in DEFAULT_ROLE_CARDS]

    def _normalize_card(self, item: dict) -> dict[str, str]:
        card: dict[str, str] = {}
        for key in ROLE_CARD_FIELDS:
            value = item.get(key, "")
            if key == "model_preset":
                if isinstance(value, str):
                    card[key] = value or "{}"
                else:
                    card[key] = json.dumps(value or {}, ensure_ascii=False)
            else:
                card[key] = str(value)
        return card

    def list_cards(self) -> list[dict]:
        self.ensure_defaults()
        cards = self.db.list_role_cards()
        order = {card["name"]: index for index, card in enumerate(self._load_config_cards())}
        return sorted(cards, key=lambda card: (order.get(card["name"], 999), card["id"]))

    def save_card(self, card: dict[str, str]) -> int:
        existing = None
        if card.get("name"):
            existing_cards = self.db.list_role_cards()
            existing = next((item for item in existing_cards if item["name"] == card["name"]), None)
        normalized = {}
        for key in ROLE_CARD_FIELDS:
            fallback = existing.get(key, "") if existing else ""
            value = card.get(key, fallback)
            if key == "model_preset" and not isinstance(value, str):
                value = json.dumps(value or {}, ensure_ascii=False)
            normalized[key] = str(value).strip()
        if not normalized["model_preset"]:
            normalized["model_preset"] = "{}"
        try:
            preset = json.loads(normalized["model_preset"])
        except json.JSONDecodeError as exc:
            raise ValueError("推理预设必须是合法 JSON。") from exc
        if not isinstance(preset, dict):
            raise ValueError("推理预设必须是 JSON 对象。")
        normalized["model_preset"] = json.dumps(self._clamp_model_preset(preset), ensure_ascii=False)
        if not normalized["name"]:
            raise ValueError("角色名称不能为空。")
        if not is_black_flower_role(normalized["name"]):
            normalized["icon_path"] = ""
        icon_path = resolve_icon_path(normalized.get("icon_path"))
        if is_black_flower_role(normalized["name"]) and (not normalized.get("icon_path") or not icon_path or not icon_path.exists()):
            normalized["icon_path"] = ensure_role_icon(normalized)
        card_id = self.db.upsert_role_card(normalized)
        self.db.log_event("INFO", "role", f"saved role card: {normalized['name']}")
        return card_id

    def _clamp_model_preset(self, preset: dict) -> dict[str, object]:
        clamped = dict(preset)
        for key, (minimum, maximum) in PRESET_LIMITS.items():
            if key not in clamped:
                continue
            try:
                value = int(clamped[key])
            except (TypeError, ValueError):
                clamped.pop(key, None)
                continue
            clamped[key] = max(minimum, min(maximum, value))
        if "do_sample" in clamped:
            clamped["do_sample"] = bool(clamped["do_sample"])
        for key in ("temperature", "top_p"):
            if key in clamped:
                try:
                    clamped[key] = max(0.05, min(1.5, float(clamped[key])))
                except (TypeError, ValueError):
                    clamped.pop(key, None)
        return clamped
