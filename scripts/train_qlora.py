from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from qwen_rolebot.training import (
    TRAINING_PRESETS,
    FineTuneConfig,
    apply_training_preset,
    train_qwen_lora,
    validate_training_dataset,
)


def main() -> None:
    parser = argparse.ArgumentParser(description="Train local Qwen LoRA adapter.")
    parser.add_argument("--base-model", default="models/qwen3-1.7b")
    parser.add_argument("--dataset", default="datasets/shorekeeper_sft.jsonl")
    parser.add_argument("--output", default="outputs/shorekeeper_lora_adapter_qwen3_1_7b")
    parser.add_argument("--preset", choices=TRAINING_PRESETS.keys(), default="balanced")
    parser.add_argument("--epochs", type=float)
    parser.add_argument("--max-steps", type=int)
    parser.add_argument("--max-seq-length", type=int)
    parser.add_argument("--learning-rate", type=float)
    parser.add_argument("--grad-accum", type=int)
    parser.add_argument("--lora-r", type=int)
    parser.add_argument("--lora-alpha", type=int)
    parser.add_argument("--check-dataset", action="store_true", help="Only validate the JSONL dataset and exit.")
    args = parser.parse_args()

    if args.check_dataset:
        print(json.dumps(validate_training_dataset(args.dataset), ensure_ascii=False, indent=2))
        return

    cfg = apply_training_preset(
        FineTuneConfig(base_model=args.base_model, dataset_path=args.dataset, output_dir=args.output),
        args.preset,
    )
    if args.epochs is not None:
        cfg.num_train_epochs = args.epochs
    if args.max_steps is not None:
        cfg.max_steps = args.max_steps
    if args.max_seq_length is not None:
        cfg.max_seq_length = args.max_seq_length
    if args.learning_rate is not None:
        cfg.learning_rate = args.learning_rate
    if args.grad_accum is not None:
        cfg.gradient_accumulation_steps = args.grad_accum
    if args.lora_r is not None:
        cfg.lora_r = args.lora_r
    if args.lora_alpha is not None:
        cfg.lora_alpha = args.lora_alpha

    print(json.dumps(train_qwen_lora(cfg), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
