"""QLoRA fine-tuning entry points for the local Qwen model."""

from __future__ import annotations

import json
import inspect
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

from .app_paths import get_paths


@dataclass
class FineTuneConfig:
    base_model: str = "models/qwen3-1.7b"
    dataset_path: str = "datasets/shorekeeper_sft.jsonl"
    output_dir: str = "outputs/shorekeeper_lora_adapter_qwen3_1_7b"
    max_seq_length: int = 1024
    num_train_epochs: float = 1.0
    learning_rate: float = 2e-4
    per_device_train_batch_size: int = 1
    gradient_accumulation_steps: int = 8
    logging_steps: int = 5
    save_steps: int = 50
    max_steps: int = -1
    lora_r: int = 16
    lora_alpha: int = 32
    lora_dropout: float = 0.05
    preset_name: str = "balanced"


TRAINING_PRESETS: dict[str, dict[str, Any]] = {
    "smoke": {
        "max_seq_length": 512,
        "num_train_epochs": 1.0,
        "learning_rate": 2e-4,
        "gradient_accumulation_steps": 4,
        "logging_steps": 2,
        "save_steps": 20,
        "max_steps": 20,
        "lora_r": 8,
        "lora_alpha": 16,
        "lora_dropout": 0.05,
    },
    "fast": {
        "max_seq_length": 768,
        "num_train_epochs": 1.0,
        "learning_rate": 2e-4,
        "gradient_accumulation_steps": 4,
        "logging_steps": 5,
        "save_steps": 60,
        "max_steps": 120,
        "lora_r": 8,
        "lora_alpha": 16,
        "lora_dropout": 0.05,
    },
    "balanced": {
        "max_seq_length": 1024,
        "num_train_epochs": 1.0,
        "learning_rate": 1.5e-4,
        "gradient_accumulation_steps": 8,
        "logging_steps": 5,
        "save_steps": 100,
        "max_steps": 300,
        "lora_r": 16,
        "lora_alpha": 32,
        "lora_dropout": 0.05,
    },
    "quality": {
        "max_seq_length": 1280,
        "num_train_epochs": 2.0,
        "learning_rate": 1e-4,
        "gradient_accumulation_steps": 8,
        "logging_steps": 10,
        "save_steps": 120,
        "max_steps": -1,
        "lora_r": 16,
        "lora_alpha": 32,
        "lora_dropout": 0.05,
    },
}


def apply_training_preset(config: FineTuneConfig, preset_name: str) -> FineTuneConfig:
    values = TRAINING_PRESETS.get(preset_name)
    if not values:
        raise ValueError(f"未知训练档位：{preset_name}")
    for key, value in values.items():
        setattr(config, key, value)
    config.preset_name = preset_name
    return config


def load_jsonl_dataset(dataset_path: Path) -> list[dict[str, Any]]:
    records: list[dict[str, Any]] = []
    with dataset_path.open("r", encoding="utf-8") as file:
        for line in file:
            line = line.strip()
            if line:
                records.append(json.loads(line))
    return records


def resolve_project_path(path: str | Path) -> Path:
    target = Path(path)
    if not target.is_absolute():
        target = get_paths().root / target
    return target.resolve()


def validate_training_dataset(dataset_path: str | Path) -> dict[str, Any]:
    path = resolve_project_path(dataset_path)
    report: dict[str, Any] = {
        "path": str(path),
        "exists": path.exists(),
        "records": 0,
        "bad_lines": 0,
        "empty_messages": 0,
        "missing_user": 0,
        "missing_assistant": 0,
        "empty_content": 0,
        "duplicate_records": 0,
        "avg_chars": 0,
        "max_chars": 0,
        "roles": {},
        "warnings": [],
        "ok": False,
    }
    if not path.exists():
        report["warnings"].append("训练集文件不存在。")
        return report

    total_chars = 0
    seen: set[str] = set()
    with path.open("r", encoding="utf-8") as file:
        for line_number, raw_line in enumerate(file, start=1):
            line = raw_line.strip()
            if not line:
                continue
            try:
                item = json.loads(line)
            except json.JSONDecodeError:
                report["bad_lines"] += 1
                if len(report["warnings"]) < 5:
                    report["warnings"].append(f"第 {line_number} 行不是合法 JSON。")
                continue
            messages = item.get("messages") if isinstance(item, dict) else None
            if not isinstance(messages, list) or not messages:
                report["empty_messages"] += 1
                continue
            report["records"] += 1
            compact = []
            roles_in_record: set[str] = set()
            chars = 0
            for message in messages:
                if not isinstance(message, dict):
                    report["empty_content"] += 1
                    continue
                role = str(message.get("role") or "")
                content = str(message.get("content") or "").strip()
                if not content:
                    report["empty_content"] += 1
                if role:
                    roles_in_record.add(role)
                    report["roles"][role] = int(report["roles"].get(role, 0)) + 1
                chars += len(content)
                compact.append(f"{role}:{content}")
            if "user" not in roles_in_record:
                report["missing_user"] += 1
            if "assistant" not in roles_in_record:
                report["missing_assistant"] += 1
            total_chars += chars
            report["max_chars"] = max(int(report["max_chars"]), chars)
            signature = "\n".join(compact)
            if signature in seen:
                report["duplicate_records"] += 1
            else:
                seen.add(signature)

    records = int(report["records"])
    report["avg_chars"] = round(total_chars / records, 1) if records else 0
    if records == 0:
        report["warnings"].append("没有找到可训练记录。")
    if int(report["bad_lines"]) > 0:
        report["warnings"].append("存在坏 JSON 行，建议清洗后再训练。")
    if int(report["missing_assistant"]) > 0 or int(report["missing_user"]) > 0:
        report["warnings"].append("部分记录缺少 user 或 assistant 消息。")
    if int(report["duplicate_records"]) > max(5, records // 5):
        report["warnings"].append("重复样本偏多，可能影响微调效果。")
    report["ok"] = records > 0 and not report["bad_lines"] and not report["empty_messages"]
    return report


def train_qwen_lora(config: FineTuneConfig | None = None) -> dict[str, Any]:
    cfg = config or FineTuneConfig()
    dataset_path = resolve_project_path(cfg.dataset_path)
    output_dir = resolve_project_path(cfg.output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    import torch
    from datasets import Dataset
    from peft import LoraConfig, get_peft_model, prepare_model_for_kbit_training
    from transformers import (
        AutoModelForCausalLM,
        AutoTokenizer,
        BitsAndBytesConfig,
        DataCollatorForLanguageModeling,
        Trainer,
        TrainingArguments,
    )

    if not torch.cuda.is_available():
        raise RuntimeError("当前 PyTorch 不能识别 CUDA，QLoRA 训练需要先安装 CUDA 版 PyTorch。")
    torch.backends.cuda.matmul.allow_tf32 = True
    torch.backends.cudnn.allow_tf32 = True
    bf16_supported = bool(getattr(torch.cuda, "is_bf16_supported", lambda: False)())
    compute_dtype = torch.bfloat16 if bf16_supported else torch.float16

    tokenizer = AutoTokenizer.from_pretrained(cfg.base_model, trust_remote_code=True)
    if tokenizer.pad_token is None:
        tokenizer.pad_token = tokenizer.eos_token
    tokenizer.padding_side = "right"
    quant_config = BitsAndBytesConfig(
        load_in_4bit=True,
        bnb_4bit_quant_type="nf4",
        bnb_4bit_use_double_quant=True,
        bnb_4bit_compute_dtype=compute_dtype,
    )
    model = AutoModelForCausalLM.from_pretrained(
        cfg.base_model,
        trust_remote_code=True,
        device_map="auto",
        quantization_config=quant_config,
    )
    model.config.use_cache = False
    model = prepare_model_for_kbit_training(model)
    lora_config = LoraConfig(
        r=cfg.lora_r,
        lora_alpha=cfg.lora_alpha,
        lora_dropout=cfg.lora_dropout,
        bias="none",
        task_type="CAUSAL_LM",
        target_modules=["q_proj", "k_proj", "v_proj", "o_proj", "gate_proj", "up_proj", "down_proj"],
    )
    model = get_peft_model(model, lora_config)

    records = load_jsonl_dataset(dataset_path)
    dataset = Dataset.from_list(records)

    def format_record(record: dict[str, Any]) -> dict[str, Any]:
        text = tokenizer.apply_chat_template(
            record["messages"],
            tokenize=False,
            add_generation_prompt=False,
            enable_thinking=False,
        )
        tokenized = tokenizer(
            text,
            truncation=True,
            max_length=cfg.max_seq_length,
        )
        tokenized["labels"] = list(tokenized["input_ids"])
        return tokenized

    tokenized_dataset = dataset.map(format_record, remove_columns=dataset.column_names)
    collator = DataCollatorForLanguageModeling(tokenizer=tokenizer, mlm=False)

    training_kwargs: dict[str, Any] = {
        "output_dir": str(output_dir),
        "per_device_train_batch_size": cfg.per_device_train_batch_size,
        "gradient_accumulation_steps": cfg.gradient_accumulation_steps,
        "learning_rate": cfg.learning_rate,
        "num_train_epochs": cfg.num_train_epochs,
        "max_steps": cfg.max_steps,
        "logging_steps": cfg.logging_steps,
        "save_steps": cfg.save_steps,
        "save_strategy": "steps",
        "fp16": not bf16_supported,
        "bf16": bf16_supported,
        "report_to": [],
        "gradient_checkpointing": True,
        "optim": "paged_adamw_8bit",
    }
    supported_training_args = set(inspect.signature(TrainingArguments.__init__).parameters)
    if "group_by_length" in supported_training_args:
        training_kwargs["group_by_length"] = True
    if "tf32" in supported_training_args:
        training_kwargs["tf32"] = True
    args = TrainingArguments(**training_kwargs)
    trainer = Trainer(
        model=model,
        args=args,
        train_dataset=tokenized_dataset,
        data_collator=collator,
    )
    train_output = trainer.train()
    model.save_pretrained(output_dir)
    tokenizer.save_pretrained(output_dir)

    summary = {
        "config": asdict(cfg),
        "train_loss": float(train_output.training_loss),
        "global_step": int(train_output.global_step),
        "output_dir": str(output_dir),
    }
    (output_dir / "train_summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    return summary
