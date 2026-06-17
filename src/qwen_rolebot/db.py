"""SQLite storage for users, chats, roles, logs, and training runs."""

from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path
from typing import Any, Iterator


class DatabaseError(RuntimeError):
    """Raised when a SQLite operation cannot be completed."""


def utc_now() -> str:
    return datetime.utcnow().replace(microsecond=0).isoformat() + "Z"


class Database:
    def __init__(self, db_path: Path):
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)

    @contextmanager
    def connect(self) -> Iterator[sqlite3.Connection]:
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        try:
            yield conn
            conn.commit()
        except sqlite3.Error as exc:
            conn.rollback()
            raise DatabaseError(str(exc)) from exc
        finally:
            conn.close()

    def initialize(self) -> None:
        with self.connect() as conn:
            conn.executescript(
                """
                PRAGMA foreign_keys = ON;

                CREATE TABLE IF NOT EXISTS users (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    username TEXT NOT NULL UNIQUE,
                    password_hash TEXT NOT NULL,
                    role TEXT NOT NULL CHECK(role IN ('admin', 'user')),
                    active INTEGER NOT NULL DEFAULT 1,
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS role_cards (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    name TEXT NOT NULL UNIQUE,
                    persona TEXT NOT NULL,
                    tone TEXT NOT NULL,
                    boundaries TEXT NOT NULL,
                    tool_policy TEXT NOT NULL,
                    skill_pack TEXT NOT NULL DEFAULT '',
                    model_preset TEXT NOT NULL DEFAULT '{}',
                    adapter_path TEXT NOT NULL DEFAULT '',
                    icon_path TEXT NOT NULL DEFAULT '',
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS chat_conversations (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    user_id INTEGER NOT NULL,
                    role_card_id INTEGER,
                    title TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    FOREIGN KEY(user_id) REFERENCES users(id),
                    FOREIGN KEY(role_card_id) REFERENCES role_cards(id)
                );

                CREATE TABLE IF NOT EXISTS chat_messages (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    user_id INTEGER NOT NULL,
                    role_card_id INTEGER,
                    sender TEXT NOT NULL,
                    content TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    FOREIGN KEY(user_id) REFERENCES users(id),
                    FOREIGN KEY(role_card_id) REFERENCES role_cards(id)
                );

                CREATE TABLE IF NOT EXISTS chat_memory (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    user_id INTEGER NOT NULL,
                    role_card_id INTEGER NOT NULL,
                    summary TEXT NOT NULL,
                    message_count INTEGER NOT NULL DEFAULT 0,
                    updated_at TEXT NOT NULL,
                    UNIQUE(user_id, role_card_id),
                    FOREIGN KEY(user_id) REFERENCES users(id),
                    FOREIGN KEY(role_card_id) REFERENCES role_cards(id)
                );

                CREATE TABLE IF NOT EXISTS tool_calls (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    user_id INTEGER NOT NULL,
                    tool_name TEXT NOT NULL,
                    args_json TEXT NOT NULL,
                    status TEXT NOT NULL,
                    result TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    FOREIGN KEY(user_id) REFERENCES users(id)
                );

                CREATE TABLE IF NOT EXISTS training_runs (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    name TEXT NOT NULL,
                    status TEXT NOT NULL,
                    dataset_path TEXT NOT NULL,
                    output_dir TEXT NOT NULL,
                    base_model TEXT NOT NULL,
                    metrics_json TEXT NOT NULL DEFAULT '{}',
                    created_at TEXT NOT NULL,
                    finished_at TEXT
                );

                CREATE TABLE IF NOT EXISTS app_logs (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    level TEXT NOT NULL,
                    category TEXT NOT NULL,
                    message TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );
                """
            )
            self._ensure_column(conn, "role_cards", "skill_pack", "TEXT NOT NULL DEFAULT ''")
            self._ensure_column(conn, "role_cards", "model_preset", "TEXT NOT NULL DEFAULT '{}'")
            self._ensure_column(conn, "role_cards", "adapter_path", "TEXT NOT NULL DEFAULT ''")
            self._ensure_column(conn, "role_cards", "icon_path", "TEXT NOT NULL DEFAULT ''")
            self._ensure_column(conn, "chat_messages", "conversation_id", "INTEGER")
            self._migrate_legacy_chat_conversations(conn)

    def _ensure_column(self, conn: sqlite3.Connection, table: str, column: str, definition: str) -> None:
        columns = {row["name"] for row in conn.execute(f"PRAGMA table_info({table})").fetchall()}
        if column not in columns:
            conn.execute(f"ALTER TABLE {table} ADD COLUMN {column} {definition}")

    def _migrate_legacy_chat_conversations(self, conn: sqlite3.Connection) -> None:
        rows = conn.execute(
            """
            SELECT user_id, role_card_id, MIN(created_at) AS created_at, MAX(created_at) AS updated_at
            FROM chat_messages
            WHERE conversation_id IS NULL
            GROUP BY user_id, role_card_id
            """
        ).fetchall()
        for row in rows:
            user_id = int(row["user_id"])
            role_card_id = row["role_card_id"]
            role_filter = "role_card_id IS NULL" if role_card_id is None else "role_card_id = ?"
            params: list[Any] = [user_id]
            if role_card_id is not None:
                params.append(int(role_card_id))
            first_message = conn.execute(
                f"""
                SELECT content
                FROM chat_messages
                WHERE user_id = ? AND {role_filter} AND conversation_id IS NULL AND sender = 'user'
                ORDER BY id ASC
                LIMIT 1
                """,
                params,
            ).fetchone()
            title = self._conversation_title_from_content(first_message["content"] if first_message else "")
            created_at = row["created_at"] or utc_now()
            updated_at = row["updated_at"] or created_at
            cur = conn.execute(
                """
                INSERT INTO chat_conversations(user_id, role_card_id, title, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?)
                """,
                (user_id, role_card_id, title, created_at, updated_at),
            )
            conversation_id = int(cur.lastrowid)
            update_params: list[Any] = [conversation_id, user_id]
            if role_card_id is not None:
                update_params.append(int(role_card_id))
            conn.execute(
                f"""
                UPDATE chat_messages
                SET conversation_id = ?
                WHERE user_id = ? AND {role_filter} AND conversation_id IS NULL
                """,
                update_params,
            )

    @staticmethod
    def _conversation_title_from_content(content: str) -> str:
        text = " ".join(str(content).strip().split())
        if not text:
            return "历史对话"
        for mark in ("？", "?", "。", "！", "!", "，", ","):
            if mark in text:
                part = text.split(mark, 1)[0].strip()
                if len(part) >= 4:
                    text = part
                    break
        return text if len(text) <= 18 else text[:18] + "..."

    @staticmethod
    def _row(row: sqlite3.Row | None) -> dict[str, Any] | None:
        return dict(row) if row else None

    def add_user(self, username: str, password_hash: str, role: str) -> int:
        with self.connect() as conn:
            cur = conn.execute(
                "INSERT INTO users(username, password_hash, role, created_at) VALUES (?, ?, ?, ?)",
                (username, password_hash, role, utc_now()),
            )
            return int(cur.lastrowid)

    def get_user_by_username(self, username: str) -> dict[str, Any] | None:
        with self.connect() as conn:
            row = conn.execute(
                "SELECT * FROM users WHERE username = ?",
                (username,),
            ).fetchone()
            return self._row(row)

    def get_user_by_id(self, user_id: int) -> dict[str, Any] | None:
        with self.connect() as conn:
            row = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
            return self._row(row)

    def list_users(self) -> list[dict[str, Any]]:
        with self.connect() as conn:
            rows = conn.execute(
                "SELECT id, username, role, active, created_at FROM users ORDER BY id"
            ).fetchall()
            return [dict(row) for row in rows]

    def update_password(self, user_id: int, password_hash: str) -> None:
        with self.connect() as conn:
            conn.execute(
                "UPDATE users SET password_hash = ? WHERE id = ?",
                (password_hash, user_id),
            )

    def upsert_role_card(self, card: dict[str, str]) -> int:
        now = utc_now()
        with self.connect() as conn:
            existing = conn.execute(
                "SELECT id FROM role_cards WHERE name = ?",
                (card["name"],),
            ).fetchone()
            values = (
                card["name"],
                card["persona"],
                card["tone"],
                card["boundaries"],
                card["tool_policy"],
                card.get("skill_pack", ""),
                card.get("model_preset", "{}"),
                card.get("adapter_path", ""),
                card.get("icon_path", ""),
                now,
            )
            if existing:
                conn.execute(
                    """
                    UPDATE role_cards
                    SET persona = ?, tone = ?, boundaries = ?, tool_policy = ?,
                        skill_pack = ?, model_preset = ?, adapter_path = ?, icon_path = ?, updated_at = ?
                    WHERE name = ?
                    """,
                    (
                        card["persona"],
                        card["tone"],
                        card["boundaries"],
                        card["tool_policy"],
                        card.get("skill_pack", ""),
                        card.get("model_preset", "{}"),
                        card.get("adapter_path", ""),
                        card.get("icon_path", ""),
                        now,
                        card["name"],
                    ),
                )
                return int(existing["id"])
            cur = conn.execute(
                """
                INSERT INTO role_cards(name, persona, tone, boundaries, tool_policy, skill_pack, model_preset, adapter_path, icon_path, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                values,
            )
            return int(cur.lastrowid)

    def update_role_runtime_fields(self, name: str, skill_pack: str, model_preset: str, adapter_path: str = "") -> None:
        now = utc_now()
        with self.connect() as conn:
            conn.execute(
                """
                UPDATE role_cards
                SET skill_pack = ?, model_preset = ?, adapter_path = ?, updated_at = ?
                WHERE name = ?
                """,
                (skill_pack, model_preset, adapter_path, now, name),
            )

    def update_role_icon(self, name: str, icon_path: str) -> None:
        now = utc_now()
        with self.connect() as conn:
            conn.execute(
                """
                UPDATE role_cards
                SET icon_path = ?, updated_at = ?
                WHERE name = ?
                """,
                (icon_path, now, name),
            )

    def list_role_cards(self) -> list[dict[str, Any]]:
        with self.connect() as conn:
            rows = conn.execute("SELECT * FROM role_cards ORDER BY id").fetchall()
            return [dict(row) for row in rows]

    def get_role_card(self, role_card_id: int) -> dict[str, Any] | None:
        with self.connect() as conn:
            row = conn.execute(
                "SELECT * FROM role_cards WHERE id = ?",
                (role_card_id,),
            ).fetchone()
            return self._row(row)

    def add_chat_message(
        self,
        user_id: int,
        role_card_id: int | None,
        sender: str,
        content: str,
        conversation_id: int | None = None,
    ) -> None:
        with self.connect() as conn:
            conn.execute(
                """
                INSERT INTO chat_messages(user_id, role_card_id, conversation_id, sender, content, created_at)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (user_id, role_card_id, conversation_id, sender, content, utc_now()),
            )
            if conversation_id is not None:
                conn.execute(
                    "UPDATE chat_conversations SET updated_at = ? WHERE id = ? AND user_id = ?",
                    (utc_now(), conversation_id, user_id),
                )

    def get_recent_messages(
        self,
        user_id: int,
        limit: int = 12,
        role_card_id: int | None = None,
        conversation_id: int | None = None,
    ) -> list[dict[str, Any]]:
        with self.connect() as conn:
            params: list[Any] = [user_id]
            role_filter = ""
            if role_card_id is not None:
                role_filter = "AND role_card_id = ?"
                params.append(role_card_id)
            conversation_filter = ""
            if conversation_id is not None:
                conversation_filter = "AND conversation_id = ?"
                params.append(conversation_id)
            params.append(limit)
            rows = conn.execute(
                f"""
                SELECT
                    chat_messages.role_card_id,
                    chat_messages.conversation_id,
                    role_cards.name AS role_name,
                    sender,
                    content,
                    created_at
                FROM chat_messages
                LEFT JOIN role_cards ON role_cards.id = chat_messages.role_card_id
                WHERE user_id = ?
                {role_filter}
                {conversation_filter}
                ORDER BY chat_messages.id DESC
                LIMIT ?
                """,
                params,
            ).fetchall()
            return [dict(row) for row in reversed(rows)]

    def create_chat_conversation(self, user_id: int, role_card_id: int | None, title: str = "新对话") -> int:
        now = utc_now()
        clean_title = title.strip() or "新对话"
        with self.connect() as conn:
            cur = conn.execute(
                """
                INSERT INTO chat_conversations(user_id, role_card_id, title, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?)
                """,
                (user_id, role_card_id, clean_title, now, now),
            )
            return int(cur.lastrowid)

    def list_chat_conversations(
        self,
        user_id: int,
        role_card_id: int | None = None,
        limit: int = 80,
    ) -> list[dict[str, Any]]:
        with self.connect() as conn:
            params: list[Any] = [user_id]
            role_filter = ""
            if role_card_id is not None:
                role_filter = "AND chat_conversations.role_card_id = ?"
                params.append(role_card_id)
            params.append(limit)
            rows = conn.execute(
                f"""
                SELECT
                    chat_conversations.*,
                    role_cards.name AS role_name,
                    COUNT(chat_messages.id) AS message_count
                FROM chat_conversations
                LEFT JOIN role_cards ON role_cards.id = chat_conversations.role_card_id
                LEFT JOIN chat_messages ON chat_messages.conversation_id = chat_conversations.id
                WHERE chat_conversations.user_id = ?
                {role_filter}
                GROUP BY chat_conversations.id
                ORDER BY chat_conversations.updated_at DESC, chat_conversations.id DESC
                LIMIT ?
                """,
                params,
            ).fetchall()
            return [dict(row) for row in rows]

    def update_chat_conversation_title(self, user_id: int, conversation_id: int, title: str) -> None:
        clean_title = title.strip() or "新对话"
        with self.connect() as conn:
            conn.execute(
                """
                UPDATE chat_conversations
                SET title = ?, updated_at = ?
                WHERE id = ? AND user_id = ?
                """,
                (clean_title, utc_now(), conversation_id, user_id),
            )

    def clear_chat_conversation_messages(self, user_id: int, conversation_id: int) -> int:
        with self.connect() as conn:
            cur = conn.execute(
                "DELETE FROM chat_messages WHERE user_id = ? AND conversation_id = ?",
                (user_id, conversation_id),
            )
            conn.execute(
                "UPDATE chat_conversations SET title = ?, updated_at = ? WHERE id = ? AND user_id = ?",
                ("新对话", utc_now(), conversation_id, user_id),
            )
            return int(cur.rowcount or 0)

    def count_conversation_messages(self, user_id: int, conversation_id: int) -> int:
        with self.connect() as conn:
            row = conn.execute(
                "SELECT COUNT(*) AS total FROM chat_messages WHERE user_id = ? AND conversation_id = ?",
                (user_id, conversation_id),
            ).fetchone()
            return int(row["total"]) if row else 0

    def delete_test_chat_messages(self) -> int:
        with self.connect() as conn:
            cur = conn.execute(
                """
                DELETE FROM chat_messages
                WHERE lower(trim(content)) IN ('smoke test', 'smoketest')
                """
            )
            return int(cur.rowcount or 0)

    def count_chat_messages(self, user_id: int, role_card_id: int) -> int:
        with self.connect() as conn:
            row = conn.execute(
                """
                SELECT COUNT(*) AS total FROM chat_messages
                WHERE user_id = ? AND role_card_id = ?
                """,
                (user_id, role_card_id),
            ).fetchone()
            return int(row["total"]) if row else 0

    def get_chat_memory(self, user_id: int, role_card_id: int) -> dict[str, Any] | None:
        with self.connect() as conn:
            row = conn.execute(
                """
                SELECT * FROM chat_memory
                WHERE user_id = ? AND role_card_id = ?
                """,
                (user_id, role_card_id),
            ).fetchone()
            return self._row(row)

    def upsert_chat_memory(
        self,
        user_id: int,
        role_card_id: int,
        summary: str,
        message_count: int,
    ) -> None:
        now = utc_now()
        with self.connect() as conn:
            conn.execute(
                """
                INSERT INTO chat_memory(user_id, role_card_id, summary, message_count, updated_at)
                VALUES (?, ?, ?, ?, ?)
                ON CONFLICT(user_id, role_card_id)
                DO UPDATE SET summary = excluded.summary,
                              message_count = excluded.message_count,
                              updated_at = excluded.updated_at
                """,
                (user_id, role_card_id, summary, message_count, now),
            )

    def add_tool_call(
        self,
        user_id: int,
        tool_name: str,
        args: dict[str, Any],
        status: str,
        result: str,
    ) -> None:
        with self.connect() as conn:
            conn.execute(
                """
                INSERT INTO tool_calls(user_id, tool_name, args_json, status, result, created_at)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (user_id, tool_name, json.dumps(args, ensure_ascii=False), status, result, utc_now()),
            )

    def list_tool_calls(self, limit: int = 100) -> list[dict[str, Any]]:
        with self.connect() as conn:
            rows = conn.execute(
                "SELECT * FROM tool_calls ORDER BY id DESC LIMIT ?",
                (limit,),
            ).fetchall()
            return [dict(row) for row in rows]

    def add_training_run(
        self,
        name: str,
        dataset_path: str,
        output_dir: str,
        base_model: str,
    ) -> int:
        with self.connect() as conn:
            cur = conn.execute(
                """
                INSERT INTO training_runs(name, status, dataset_path, output_dir, base_model, created_at)
                VALUES (?, 'running', ?, ?, ?, ?)
                """,
                (name, dataset_path, output_dir, base_model, utc_now()),
            )
            return int(cur.lastrowid)

    def finish_training_run(self, run_id: int, status: str, metrics: dict[str, Any]) -> None:
        with self.connect() as conn:
            conn.execute(
                """
                UPDATE training_runs
                SET status = ?, metrics_json = ?, finished_at = ?
                WHERE id = ?
                """,
                (status, json.dumps(metrics, ensure_ascii=False), utc_now(), run_id),
            )

    def list_training_runs(self, limit: int = 50) -> list[dict[str, Any]]:
        with self.connect() as conn:
            rows = conn.execute(
                "SELECT * FROM training_runs ORDER BY id DESC LIMIT ?",
                (limit,),
            ).fetchall()
            return [dict(row) for row in rows]

    def log_event(self, level: str, category: str, message: str) -> None:
        with self.connect() as conn:
            conn.execute(
                "INSERT INTO app_logs(level, category, message, created_at) VALUES (?, ?, ?, ?)",
                (level.upper(), category, message, utc_now()),
            )

    def list_logs(self, limit: int = 200) -> list[dict[str, Any]]:
        with self.connect() as conn:
            rows = conn.execute(
                "SELECT * FROM app_logs ORDER BY id DESC LIMIT ?",
                (limit,),
            ).fetchall()
            return [dict(row) for row in rows]
