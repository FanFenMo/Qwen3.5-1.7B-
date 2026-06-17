"""Whitelisted local computer actions."""

from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any

from .app_paths import get_paths
from .db import Database


DEFAULT_WHITELIST = {
    "safe_directories": ["data", "data/notes", "docs"],
    "allowed_open_paths": ["README.md", "docs/course_project_report.md"],
    "max_list_items": 40,
}


@dataclass(frozen=True)
class ToolResult:
    ok: bool
    message: str
    data: dict[str, Any] | None = None


class ToolExecutor:
    def __init__(self, db: Database | None = None):
        self.paths = get_paths()
        self.db = db
        self.config_path = self.paths.config_dir / "tool_whitelist.json"
        self.config = self._load_config()

    def _load_config(self) -> dict[str, Any]:
        if not self.config_path.exists():
            self.config_path.parent.mkdir(parents=True, exist_ok=True)
            self.config_path.write_text(
                json.dumps(DEFAULT_WHITELIST, ensure_ascii=False, indent=2),
                encoding="utf-8",
            )
            return dict(DEFAULT_WHITELIST)
        try:
            loaded = json.loads(self.config_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            loaded = {}
        return {**DEFAULT_WHITELIST, **loaded}

    def execute(self, user_id: int, tool_name: str, args: dict[str, Any] | None = None) -> ToolResult:
        args = args or {}
        handlers = {
            "get_time": self._get_time,
            "write_note": self._write_note,
            "list_safe_dir": self._list_safe_dir,
            "open_readme": self._open_readme,
            "open_allowed_path": self._open_allowed_path,
        }
        if tool_name not in handlers:
            result = ToolResult(False, f"工具 {tool_name} 不在白名单中。")
            self._record(user_id, tool_name, args, result)
            return result
        result = handlers[tool_name](args)
        self._record(user_id, tool_name, args, result)
        return result

    def _record(self, user_id: int, tool_name: str, args: dict[str, Any], result: ToolResult) -> None:
        if not self.db:
            return
        self.db.add_tool_call(
            user_id=user_id,
            tool_name=tool_name,
            args=args,
            status="ok" if result.ok else "rejected",
            result=result.message,
        )

    def _get_time(self, args: dict[str, Any]) -> ToolResult:
        now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        return ToolResult(True, f"当前本地时间是 {now}。", {"time": now})

    def _write_note(self, args: dict[str, Any]) -> ToolResult:
        content = str(args.get("content", "")).strip()
        if not content:
            return ToolResult(False, "便签内容不能为空。")
        raw_title = str(args.get("title", "note")).strip() or "note"
        title = re.sub(r"[^0-9A-Za-z_\-\u4e00-\u9fff]+", "_", raw_title)[:32]
        note_dir = self.paths.data_dir / "notes"
        note_dir.mkdir(parents=True, exist_ok=True)
        note_path = note_dir / f"{datetime.now().strftime('%Y%m%d_%H%M%S')}_{title}.md"
        note_path.write_text(f"# {raw_title}\n\n{content}\n", encoding="utf-8")
        return ToolResult(True, f"便签已写入：{note_path.relative_to(self.paths.root)}")

    def _list_safe_dir(self, args: dict[str, Any]) -> ToolResult:
        relative = str(args.get("path", "data")).strip() or "data"
        target = self._resolve_under_safe_dir(relative)
        if not target:
            return ToolResult(False, "只能列出白名单目录。")
        if not target.exists() or not target.is_dir():
            return ToolResult(False, "目录不存在或不是文件夹。")
        max_items = int(self.config.get("max_list_items", 40))
        names = [child.name for child in sorted(target.iterdir())[:max_items]]
        return ToolResult(True, "目录内容：\n" + ("\n".join(names) if names else "空目录"), {"items": names})

    def _open_readme(self, args: dict[str, Any]) -> ToolResult:
        return self._open_path(self.paths.root / "README.md")

    def _open_allowed_path(self, args: dict[str, Any]) -> ToolResult:
        relative = str(args.get("path", "")).strip()
        if relative not in self.config.get("allowed_open_paths", []):
            return ToolResult(False, "该路径不在允许打开的白名单中。")
        return self._open_path((self.paths.root / relative).resolve())

    def _open_path(self, path: Path) -> ToolResult:
        if not path.exists():
            return ToolResult(False, "目标文件不存在。")
        if os.name == "nt":
            os.startfile(path)  # type: ignore[attr-defined]
            return ToolResult(True, f"已打开：{path.name}")
        return ToolResult(False, "当前只在 Windows 上开放打开文件功能。")

    def _resolve_under_safe_dir(self, relative: str) -> Path | None:
        try:
            target = (self.paths.root / relative).resolve()
            for safe in self.config.get("safe_directories", []):
                safe_path = (self.paths.root / safe).resolve()
                if target == safe_path or target.is_relative_to(safe_path):
                    return target
        except (OSError, ValueError):
            return None
        return None

