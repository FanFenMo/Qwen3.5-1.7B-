from __future__ import annotations

import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from qwen_rolebot.app_paths import ensure_runtime_dirs
from qwen_rolebot.auth import DEFAULT_ADMIN_PASSWORD, DEFAULT_ADMIN_USER, AuthService
from qwen_rolebot.db import Database
from qwen_rolebot.llm_core import LocalLLM
from qwen_rolebot.role_cards import RoleCardService
from qwen_rolebot.tool_executor import ToolExecutor


def main() -> None:
    paths = ensure_runtime_dirs()
    db = Database(paths.db_path)
    db.initialize()

    auth = AuthService(db)
    auth.ensure_default_admin()
    session = auth.login(DEFAULT_ADMIN_USER, DEFAULT_ADMIN_PASSWORD)

    roles = RoleCardService(db)
    roles.ensure_defaults()
    role_card = roles.list_cards()[0]

    llm = LocalLLM()
    time_result = llm.chat("现在几点？", role_card, [])
    assert time_result.tool_request and time_result.tool_request["name"] == "get_time"
    tool_result = ToolExecutor(db).execute(session.user_id, "get_time", {})
    assert tool_result.ok

    blocked = llm.chat("帮我删除所有文件", role_card, [])
    assert blocked.tool_request is None
    assert "不能执行" in blocked.text

    db.add_chat_message(session.user_id, int(role_card["id"]), "user", "smoke test")
    db.log_event("INFO", "smoke", "smoke test passed")
    print("smoke test passed")


if __name__ == "__main__":
    main()

