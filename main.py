from __future__ import annotations

import os
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parent
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

def choose_ui_mode(argv: list[str]) -> str:
    mode = os.environ.get("QWEN_ROLEBOT_UI", "simple").strip().lower()
    index = 0
    while index < len(argv):
        arg = argv[index].strip().lower()
        if arg in {"--blackshore", "--qt", "--flow", "--dynamic"}:
            return "dynamic"
        if arg in {"--simple", "--tk", "--tkinter"}:
            return "simple"
        if arg == "--ui" and index + 1 < len(argv):
            mode = argv[index + 1].strip().lower()
            index += 1
        elif arg.startswith("--ui="):
            mode = arg.split("=", 1)[1].strip().lower()
        index += 1
    if mode in {"blackshore", "qt", "pyside6", "flow", "dynamic"}:
        return "dynamic"
    return "simple"


def run_simple_ui() -> None:
    from qwen_rolebot.ui import run_app

    run_app()


def run_dynamic_ui() -> None:
    try:
        from qwen_rolebot.qt_ui import run_app
    except ImportError as exc:
        print(f"PySide6 动态 UI 不可用，已回退到基础 UI：{exc}")
        run_simple_ui()
        return
    run_app()


if __name__ == "__main__":
    if choose_ui_mode(sys.argv[1:]) == "dynamic":
        run_dynamic_ui()
    else:
        run_simple_ui()
