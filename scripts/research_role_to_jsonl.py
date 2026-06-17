from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from qwen_rolebot.app_paths import ensure_runtime_dirs
from qwen_rolebot.db import Database
from qwen_rolebot.role_cards import RoleCardService
from qwen_rolebot.role_research import RoleResearchConfig, RoleSourceDiscoverer, research_role


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Research a role by keyword and export role card plus QLoRA JSONL.")
    parser.add_argument("--keyword", required=True, help="Role keyword, for example 守岸人.")
    parser.add_argument("--requirement", default="", help="Extra data requirement.")
    parser.add_argument("--url", action="append", default=[], help="Optional seed URL. Can be passed more than once.")
    parser.add_argument("--no-search", action="store_true", help="Only use known candidates and manual URLs.")
    parser.add_argument("--discover-only", action="store_true", help="Only print candidate sources.")
    parser.add_argument("--max-sources", type=int, default=8)
    parser.add_argument("--timeout", type=int, default=20)
    parser.add_argument("--audit-mode", choices=["rules", "hybrid"], default="rules")
    parser.add_argument("--facts-output", type=Path)
    parser.add_argument("--dataset-output", type=Path)
    parser.add_argument("--target-records", type=int, default=160)
    parser.add_argument("--save-card", action="store_true", help="Save generated role card into SQLite.")
    parser.add_argument("--supplement-role", help="Use an existing role card by name and only export supplemental JSONL.")
    parser.add_argument("--json", action="store_true", help="Print machine-readable summary instead of markdown.")
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    ensure_runtime_dirs()
    if args.discover_only:
        candidates = RoleSourceDiscoverer(timeout=args.timeout).discover(
            args.keyword,
            args.requirement,
            args.url,
            search_web=not args.no_search,
        )
        for item in candidates[: args.max_sources]:
            print(item.to_markdown())
        return 0

    base_role_card = None
    if args.supplement_role:
        paths = ensure_runtime_dirs()
        db = Database(paths.db_path)
        db.initialize()
        service = RoleCardService(db)
        service.ensure_defaults()
        cards = service.list_cards()
        base_role_card = next((card for card in cards if card["name"] == args.supplement_role), None)
        if not base_role_card:
            print(f"找不到角色卡：{args.supplement_role}", file=sys.stderr)
            return 2

    result = research_role(
        RoleResearchConfig(
            keyword=args.keyword,
            requirement=args.requirement,
            seed_urls=args.url,
            search_web=not args.no_search,
            max_sources=args.max_sources,
            timeout=args.timeout,
            audit_mode=args.audit_mode,
            facts_output_path=args.facts_output,
            dataset_output_path=args.dataset_output,
            target_records=args.target_records,
            base_role_card=base_role_card,
            save_as_new_role=base_role_card is None,
            log_callback=lambda message: print("[progress]", message, file=sys.stderr),
        )
    )

    saved_card_id = None
    if args.save_card and base_role_card is None:
        paths = ensure_runtime_dirs()
        db = Database(paths.db_path)
        db.initialize()
        service = RoleCardService(db)
        service.ensure_defaults()
        saved_card_id = service.save_card(result.role_card)
    elif args.save_card and base_role_card is not None:
        print("补充模式不会覆盖已有角色卡，已忽略 --save-card。", file=sys.stderr)

    summary = {
        "keyword": result.keyword,
        "selected_urls": result.selected_urls,
        "facts_output": result.crawl_report.get("output_path"),
        "dataset_output": result.dataset_report.get("output_path"),
        "dataset_records": result.dataset_report.get("records"),
        "sources_path": result.sources_path,
        "saved_card_id": saved_card_id,
        "supplement_role": args.supplement_role,
    }
    if args.json:
        print(json.dumps(summary, ensure_ascii=False, indent=2))
    else:
        print(result.to_markdown())
        if saved_card_id is not None:
            print(f"\n角色卡已保存到 SQLite，id={saved_card_id}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
