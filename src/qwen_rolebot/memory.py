"""Lightweight long-term chat memory for faster prompts."""

from __future__ import annotations

import re
from typing import Any

from .db import Database


SUMMARY_UPDATE_EVERY = 6
SUMMARY_MESSAGE_LIMIT = 24
SUMMARY_MAX_CHARS = 420


class MemoryService:
    def __init__(self, db: Database):
        self.db = db

    def get_summary(self, user_id: int, role_card_id: int) -> str:
        memory = self.db.get_chat_memory(user_id, role_card_id)
        return str(memory["summary"]) if memory else ""

    def maybe_update_summary(self, user_id: int, role_card_id: int) -> str:
        total = self.db.count_chat_messages(user_id, role_card_id)
        memory = self.db.get_chat_memory(user_id, role_card_id)
        if memory and total - int(memory["message_count"]) < SUMMARY_UPDATE_EVERY:
            return str(memory["summary"])

        recent = self.db.get_recent_messages(
            user_id,
            limit=SUMMARY_MESSAGE_LIMIT,
            role_card_id=role_card_id,
        )
        summary = self._build_summary(recent)
        self.db.upsert_chat_memory(user_id, role_card_id, summary, total)
        self.db.log_event(
            "INFO",
            "memory",
            f"updated summary user_id={user_id} role_card_id={role_card_id} messages={total} chars={len(summary)}",
        )
        return summary

    def _build_summary(self, messages: list[dict[str, Any]]) -> str:
        user_messages = [
            self._clean(item["content"])
            for item in messages
            if item.get("sender") == "user" and self._clean(item.get("content", ""))
        ]
        user_messages = [item for item in user_messages if item.lower() != "smoke test"]
        recent_topics = self._unique(user_messages[-8:])

        preferences: list[str] = []
        joined = " ".join(user_messages)
        if any(word in joined for word in ("快", "速度", "提速", "等待", "卡")):
            preferences.append("用户偏好更快、更短的回复。")
        if any(word in joined for word in ("黑海岸", "守岸人", "黑花")):
            preferences.append("用户正在打造黑海岸/守岸人风格的本地角色助手。")
        if any(word in joined for word in ("微调", "训练", "QLoRA", "数据集")):
            preferences.append("用户关注 Qwen3-1.7B QLoRA 微调和守岸人训练集。")
        if any(word in joined for word in ("release", "移植", "start.bat", "可移植")):
            preferences.append("用户要求项目能通过 start.bat 和 release 目录拷贝即用。")
        if any(word in joined for word in ("日志", "log", "卡在哪")):
            preferences.append("用户希望关键执行过程写入日志，便于排查。")

        if not preferences:
            preferences.append("用户正在使用本地 Qwen3-1.7B 聊天助手，需要回答自然、具体。")

        topic_text = "；".join(recent_topics[:5]) if recent_topics else "暂无明确近期话题"
        summary = (
            "长期记忆摘要："
            + " ".join(preferences[:4])
            + f" 最近用户关注：{topic_text}。"
            + " 回答时优先简洁、可执行，并保持友好克制的语气。"
        )
        return summary[:SUMMARY_MAX_CHARS]

    def _clean(self, text: str) -> str:
        compact = re.sub(r"\s+", " ", str(text)).strip()
        return compact[:80]

    def _unique(self, items: list[str]) -> list[str]:
        seen: set[str] = set()
        result: list[str] = []
        for item in items:
            key = item.lower()
            if key in seen:
                continue
            seen.add(key)
            result.append(item)
        return result
