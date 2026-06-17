from __future__ import annotations

import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from qwen_rolebot.app_paths import ensure_runtime_dirs
from qwen_rolebot.auth import AuthService
from qwen_rolebot.db import Database
from qwen_rolebot.role_cards import RoleCardService


def main() -> None:
    paths = ensure_runtime_dirs()
    db = Database(paths.db_path)
    db.initialize()
    auth = AuthService(db)
    auth.ensure_default_admin()
    role_service = RoleCardService(db)
    role_service.ensure_defaults()
    db.log_event("INFO", "release", "initialized clean release database")
    print(f"Initialized release database: {paths.db_path}")


if __name__ == "__main__":
    main()
