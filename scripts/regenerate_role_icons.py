from __future__ import annotations

import argparse
import sys

from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from qwen_rolebot.app_paths import ensure_runtime_dirs
from qwen_rolebot.db import Database
from qwen_rolebot.role_cards import RoleCardService
from qwen_rolebot.role_icons import ensure_role_icon


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Regenerate local abstract UI icons for role cards.")
    parser.add_argument("--role", help="Only regenerate one role by name.")
    parser.add_argument("--all", action="store_true", help="Regenerate every role card icon.")
    parser.add_argument("--use-local-model", action="store_true", help="Ask the local text model for an icon design JSON before drawing.")
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    if not args.role and not args.all:
        print("请使用 --role 角色名 或 --all。")
        return 2

    paths = ensure_runtime_dirs()
    db = Database(paths.db_path)
    db.initialize()
    service = RoleCardService(db)
    service.ensure_defaults()
    cards = service.list_cards()
    if args.role:
        cards = [card for card in cards if card["name"] == args.role]
        if not cards:
            print(f"没有找到角色卡：{args.role}")
            return 2

    for card in cards:
        updated = dict(card)
        updated["icon_path"] = ""
        icon_path = ensure_role_icon(updated, force=True, use_local_model=args.use_local_model)
        updated["icon_path"] = icon_path
        service.save_card(updated)
        print(f"{updated['name']} -> {icon_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
