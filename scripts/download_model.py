from __future__ import annotations

import argparse
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from qwen_rolebot.model_downloader import (
    check_huggingface_connection,
    download_base_model,
    download_gguf_model,
)


def main() -> None:
    parser = argparse.ArgumentParser(description="Download Qwen3-1.7B assets.")
    parser.add_argument("--kind", choices=["base", "gguf"], default="base")
    args = parser.parse_args()

    if not check_huggingface_connection():
        raise SystemExit("无法连接 Hugging Face，请检查网络后重试。")

    if args.kind == "base":
        target = download_base_model()
    else:
        target = download_gguf_model()
    print(f"downloaded: {target}")


if __name__ == "__main__":
    main()
