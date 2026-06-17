"""Local LLM inference wrapper with a safe fallback mode."""

from __future__ import annotations

import json
import logging
import os
import re
import threading
import time
import gc
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .app_paths import get_paths


DANGEROUS_KEYWORDS = (
    "删除",
    "格式化",
    "关机",
    "重启",
    "注册表",
    "运行 powershell",
    "运行 cmd",
    "执行命令",
    "rm ",
    "del ",
)

RECENT_CONTEXT_MESSAGES = 3
PRELOAD_WAIT_SECONDS = 240
DEFAULT_PROMPT_BUDGET_CHARS = 1100


@dataclass(frozen=True)
class ChatResult:
    text: str
    tool_request: dict[str, Any] | None = None
    used_real_model: bool = False


class LocalLLM:
    def __init__(
        self,
        model_dir: Path | None = None,
        adapter_dir: Path | None = None,
        max_new_tokens: int = 96,
    ):
        paths = get_paths()
        self.model_dir = model_dir or paths.model_dir / "qwen3-1.7b"
        self.default_adapter_dir = adapter_dir
        self.adapter_dir: Path | None = None
        self.max_new_tokens = max_new_tokens
        self._tokenizer = None
        self._model = None
        self._loaded_adapter_dir: Path | None = None
        self._load_error: str | None = None
        self.logger = logging.getLogger("qwen_rolebot.llm")
        self._real_model_lock = threading.Lock()

    def chat(
        self,
        message: str,
        role_card: dict[str, Any],
        history: list[dict[str, str]] | None = None,
        memory_summary: str = "",
    ) -> ChatResult:
        message = message.strip()
        self.logger.info(
            "llm.chat.start chars=%s role=%s history_items=%s",
            len(message),
            role_card.get("name", ""),
            len(history or []),
        )
        tool_request = self.detect_tool_request(message)
        if tool_request and tool_request["name"] == "blocked":
            self.logger.info("llm.chat.blocked reason=%s", tool_request.get("args", {}).get("reason", "unknown"))
            return ChatResult(
                text="这个操作超出了白名单范围，我不能执行。可以换成查看时间、写便签、列安全目录或打开 README。",
                tool_request=None,
                used_real_model=False,
            )
        if tool_request:
            self.logger.info("llm.chat.tool_request name=%s", tool_request["name"])
            return ChatResult(
                text=f"我准备执行白名单工具：{tool_request['name']}。执行前会由本地安全层再检查一次。",
                tool_request=tool_request,
                used_real_model=False,
            )

        if self._can_try_real_model():
            target_adapter = self._adapter_dir_for_role(role_card)
            self.logger.info("llm.chat.real_model.start model_dir=%s adapter_dir=%s", self.model_dir, target_adapter)
            if not self._real_model_lock.acquire(blocking=False):
                if self._model is None or self._tokenizer is None:
                    self.logger.info("llm.chat.wait_preload.start timeout=%s", PRELOAD_WAIT_SECONDS)
                    acquired = self._real_model_lock.acquire(timeout=PRELOAD_WAIT_SECONDS)
                    self.logger.info("llm.chat.wait_preload.done acquired=%s", acquired)
                    if not acquired:
                        return ChatResult(text="我在处理...请等我一下", used_real_model=False)
                else:
                    self.logger.warning("llm.chat.busy real_model_request_rejected chars=%s", len(message))
                    return ChatResult(text="我在处理...请等我一下", used_real_model=False)
            try:
                generated = self._generate_with_model(message, role_card, history or [], memory_summary)
                if generated:
                    return ChatResult(text=generated, used_real_model=True)
            finally:
                self._real_model_lock.release()

        self.logger.info("llm.chat.fallback load_error=%s", self._load_error)
        return ChatResult(text=self._fallback_reply(message, role_card), used_real_model=False)

    def preload(self, role_card: dict[str, Any] | None = None) -> bool:
        if not self._can_try_real_model():
            self.logger.info("llm.preload.skip model_dir=%s load_error=%s", self.model_dir, self._load_error)
            return False
        if self.is_ready_for_role(role_card or {}):
            self.logger.info("llm.preload.ready already_loaded=True adapter_dir=%s", self._loaded_adapter_dir)
            return True
        if not self._real_model_lock.acquire(blocking=False):
            self.logger.info("llm.preload.busy")
            return False
        try:
            self.logger.info("llm.preload.start")
            ok = self._load_model(role_card)
            self.logger.info("llm.preload.done ok=%s", ok)
            return ok
        finally:
            self._real_model_lock.release()

    def is_loaded(self) -> bool:
        return self._model is not None and self._tokenizer is not None

    def is_ready_for_role(self, role_card: dict[str, Any] | None = None) -> bool:
        return (
            self._model is not None
            and self._tokenizer is not None
            and self._loaded_adapter_dir == self._adapter_dir_for_role(role_card or {})
        )

    def reset_loaded_model(self) -> bool:
        if not self._real_model_lock.acquire(blocking=False):
            self.logger.info("llm.reset.skip busy=True")
            return False
        try:
            self.logger.info("llm.reset.start")
            self._unload_model()
            self._load_error = None
            return True
        finally:
            self._real_model_lock.release()

    def load_error(self) -> str | None:
        return self._load_error

    def load_error_hint(self) -> str:
        if not self._load_error:
            return ""
        lowered = self._load_error.lower()
        if "1455" in lowered or "页面文件太小" in self._load_error or "paging file" in lowered:
            return "虚拟内存不足，已切换演示模式"
        return "模型加载失败，已切换演示模式"

    def detect_tool_request(self, message: str) -> dict[str, Any] | None:
        lowered = message.lower()
        if any(keyword in lowered or keyword in message for keyword in DANGEROUS_KEYWORDS):
            return {"name": "blocked", "args": {"reason": "dangerous_keyword"}}

        if "几点" in message or "现在时间" in message or "当前时间" in message:
            return {"name": "get_time", "args": {}}

        if "打开readme" in lowered.replace(" ", "") or "打开 README" in message or "打开说明" in message:
            return {"name": "open_readme", "args": {}}

        if "写便签" in message or "记一下" in message or "帮我记录" in message:
            content = self._extract_note_content(message)
            return {"name": "write_note", "args": {"title": "聊天便签", "content": content}}

        if "列目录" in message or "查看目录" in message or "列出目录" in message:
            path = self._extract_path(message) or "data"
            return {"name": "list_safe_dir", "args": {"path": path}}

        return None

    def _extract_note_content(self, message: str) -> str:
        match = re.search(r"[：:](.+)$", message)
        if match:
            return match.group(1).strip()
        for marker in ("写便签", "记一下", "帮我记录"):
            if marker in message:
                return message.split(marker, 1)[1].strip(" ：:") or message
        return message

    def _extract_path(self, message: str) -> str | None:
        match = re.search(r"(data/notes|data|docs)", message, flags=re.IGNORECASE)
        return match.group(1) if match else None

    def _can_try_real_model(self) -> bool:
        if self._load_error:
            return False
        return self.model_dir.exists() and any(self.model_dir.iterdir())

    def _load_model(self, role_card: dict[str, Any] | None = None) -> bool:
        target_adapter = self._adapter_dir_for_role(role_card or {})
        if self._model is not None and self._tokenizer is not None and self._loaded_adapter_dir == target_adapter:
            return True
        if self._model is not None and self._loaded_adapter_dir != target_adapter:
            self.logger.info(
                "llm.adapter.switch old=%s new=%s",
                self._loaded_adapter_dir,
                target_adapter,
            )
            self._unload_model()
        started = time.perf_counter()
        try:
            self.logger.info(
                "llm.load.imports.start model_dir=%s adapter_dir=%s",
                self.model_dir,
                target_adapter,
            )
            import torch
            from transformers import AutoModelForCausalLM, AutoTokenizer

            self.logger.info("llm.load.imports.done seconds=%.2f", time.perf_counter() - started)
            cuda_available = torch.cuda.is_available()
            device_name = torch.cuda.get_device_name(0) if cuda_available else "cpu"
            self._configure_torch_runtime(torch, cuda_available)
            self.logger.info(
                "llm.load.start model_dir=%s adapter_dir=%s cuda=%s device=%s",
                self.model_dir,
                target_adapter,
                cuda_available,
                device_name,
            )
            quant_mode = os.environ.get("QWEN_ROLEBOT_QUANT", "fp16").strip().lower()
            model_kwargs: dict[str, Any] = {
                "trust_remote_code": True,
                "local_files_only": True,
                "low_cpu_mem_usage": True,
            }
            if cuda_available and quant_mode in {"4bit", "bnb4", "bitsandbytes"}:
                from transformers import BitsAndBytesConfig

                quant_config = BitsAndBytesConfig(
                    load_in_4bit=True,
                    bnb_4bit_quant_type="nf4",
                    bnb_4bit_use_double_quant=True,
                    bnb_4bit_compute_dtype=torch.bfloat16,
                )
                model_kwargs["device_map"] = "auto"
                model_kwargs["quantization_config"] = quant_config
            elif cuda_available:
                model_kwargs["device_map"] = "auto"
                model_kwargs["dtype"] = torch.float16
                model_kwargs["attn_implementation"] = os.environ.get("QWEN_ROLEBOT_ATTENTION", "sdpa")

            self._tokenizer = AutoTokenizer.from_pretrained(
                self.model_dir,
                trust_remote_code=True,
                local_files_only=True,
            )
            self._model = AutoModelForCausalLM.from_pretrained(
                self.model_dir,
                **model_kwargs,
            )
            adapter_loaded = False
            if target_adapter and (target_adapter / "adapter_config.json").exists():
                from peft import PeftModel

                self._model = PeftModel.from_pretrained(self._model, target_adapter)
                adapter_loaded = True
                self._loaded_adapter_dir = target_adapter
                self.adapter_dir = target_adapter
            elif target_adapter:
                self.logger.warning("llm.adapter.missing adapter_dir=%s", target_adapter)
                self._loaded_adapter_dir = target_adapter
                self.adapter_dir = None
            else:
                self._loaded_adapter_dir = None
                self.adapter_dir = None
            self._configure_generation_defaults()
            self._model.eval()
            self.logger.info(
                "llm.load.done seconds=%.2f adapter_loaded=%s quant_mode=%s",
                time.perf_counter() - started,
                adapter_loaded,
                quant_mode,
            )
            return True
        except Exception as exc:  # Heavy model loading can fail for missing weights or CUDA libs.
            self._load_error = str(exc)
            self.logger.exception("llm.load.failed seconds=%.2f", time.perf_counter() - started)
            return False

    def _generate_with_model(
        self,
        message: str,
        role_card: dict[str, Any],
        history: list[dict[str, str]],
        memory_summary: str = "",
    ) -> str | None:
        if not self._load_model(role_card):
            self.logger.warning("llm.generate.skip load_error=%s", self._load_error)
            return None
        started = time.perf_counter()
        try:
            import torch

            preset = self._role_preset(role_card)
            recent_limit = self._preset_int(preset, "recent_context_messages", RECENT_CONTEXT_MESSAGES, 0, 12)
            max_new_tokens = self._preset_int(preset, "max_new_tokens", self.max_new_tokens, 16, 512)
            do_sample = bool(preset.get("do_sample", False))
            system_prompt = self._system_prompt(role_card, memory_summary, preset)
            messages = [{"role": "system", "content": system_prompt}]
            recent_history = history[-recent_limit:] if recent_limit else []
            for item in recent_history:
                sender = item.get("sender", "user")
                role = "assistant" if sender == "assistant" else "user"
                messages.append({"role": role, "content": item.get("content", "")})
            messages.append({"role": "user", "content": message})

            text = self._tokenizer.apply_chat_template(
                messages,
                tokenize=False,
                add_generation_prompt=True,
                enable_thinking=False,
            )
            self.logger.info(
                "llm.generate.start prompt_chars=%s history_items=%s max_new_tokens=%s do_sample=%s role=%s",
                len(text),
                len(recent_history),
                max_new_tokens,
                do_sample,
                role_card.get("name", ""),
            )
            inputs = self._tokenizer([text], return_tensors="pt")
            if torch.cuda.is_available():
                inputs = {key: value.to(self._model.device) for key, value in inputs.items()}
            generation_kwargs = {
                "max_new_tokens": max_new_tokens,
                "do_sample": do_sample,
                "pad_token_id": self._tokenizer.eos_token_id,
            }
            if do_sample:
                generation_kwargs["temperature"] = float(preset.get("temperature", 0.7))
                generation_kwargs["top_p"] = float(preset.get("top_p", 0.9))
            with torch.inference_mode():
                output_ids = self._model.generate(
                    **inputs,
                    **generation_kwargs,
                )
            new_tokens = output_ids[0][inputs["input_ids"].shape[-1] :]
            cleaned = self._clean_generation(self._tokenizer.decode(new_tokens, skip_special_tokens=True))
            self.logger.info(
                "llm.generate.done seconds=%.2f output_chars=%s",
                time.perf_counter() - started,
                len(cleaned),
            )
            return cleaned
        except Exception as exc:
            self._load_error = str(exc)
            self.logger.exception("llm.generate.failed seconds=%.2f", time.perf_counter() - started)
            return None

    def _adapter_dir_for_role(self, role_card: dict[str, Any]) -> Path | None:
        raw = str(role_card.get("adapter_path") or "").strip()
        adapter = Path(raw) if raw else self.default_adapter_dir
        if not adapter:
            return None
        if not adapter.is_absolute():
            adapter = get_paths().root / adapter
        return adapter.resolve()

    def _unload_model(self) -> None:
        self._model = None
        self._tokenizer = None
        self._loaded_adapter_dir = None
        self.adapter_dir = None
        gc.collect()
        try:
            import torch

            if torch.cuda.is_available():
                torch.cuda.empty_cache()
        except Exception:
            self.logger.debug("cuda cache cleanup skipped", exc_info=True)

    def _configure_torch_runtime(self, torch_module: Any, cuda_available: bool) -> None:
        if not cuda_available:
            return
        try:
            torch_module.backends.cuda.matmul.allow_tf32 = True
            torch_module.backends.cudnn.allow_tf32 = True
            torch_module.set_float32_matmul_precision("high")
        except Exception:
            self.logger.debug("torch runtime speed flags unavailable", exc_info=True)

    def _configure_generation_defaults(self) -> None:
        generation_config = getattr(self._model, "generation_config", None)
        if generation_config is None:
            return
        generation_config.do_sample = False
        for name in ("temperature", "top_p", "top_k"):
            if hasattr(generation_config, name):
                setattr(generation_config, name, None)

    def _role_preset(self, role_card: dict[str, Any]) -> dict[str, Any]:
        raw = role_card.get("model_preset", {})
        if isinstance(raw, dict):
            return raw
        try:
            loaded = json.loads(str(raw or "{}"))
        except json.JSONDecodeError:
            return {}
        return loaded if isinstance(loaded, dict) else {}

    def _preset_int(
        self,
        preset: dict[str, Any],
        key: str,
        default: int,
        minimum: int,
        maximum: int,
    ) -> int:
        try:
            value = int(preset.get(key, default))
        except (TypeError, ValueError):
            value = default
        return max(minimum, min(maximum, value))

    def _system_prompt(
        self,
        role_card: dict[str, Any],
        memory_summary: str = "",
        preset: dict[str, Any] | None = None,
    ) -> str:
        preset = preset or self._role_preset(role_card)
        prompt_budget = self._preset_int(
            preset,
            "prompt_total_chars",
            DEFAULT_PROMPT_BUDGET_CHARS,
            520,
            1800,
        )
        persona_chars = self._preset_int(preset, "prompt_persona_chars", 240, 80, 520)
        tone_chars = self._preset_int(preset, "prompt_tone_chars", 120, 50, 260)
        boundary_chars = self._preset_int(preset, "prompt_boundary_chars", 140, 60, 320)
        policy_chars = self._preset_int(preset, "prompt_policy_chars", 90, 40, 220)
        skill_chars = self._preset_int(preset, "prompt_skill_chars", 220, 0, 520)
        parts = [
            str(role_card.get("persona", ""))[:persona_chars],
            "语气要求：" + str(role_card.get("tone", ""))[:tone_chars],
            "安全边界：" + str(role_card.get("boundaries", ""))[:boundary_chars],
            "工具策略：" + str(role_card.get("tool_policy", ""))[:policy_chars],
            "回答默认简洁，优先 3-6 句话；只输出最终回复。",
        ]
        skill_pack = str(role_card.get("skill_pack", "")).strip()
        if skill_pack and skill_chars:
            parts.insert(1, "角色专长包：" + skill_pack[:skill_chars])
        if memory_summary:
            parts.append(str(memory_summary)[:420])
        return self._fit_prompt_budget(parts, prompt_budget)

    def _fit_prompt_budget(self, parts: list[str], budget: int) -> str:
        text = "\n".join(part for part in parts if part.strip())
        if len(text) <= budget:
            return text
        fixed_tail = "回答默认简洁，优先 3-6 句话；只输出最终回复。"
        trimmed: list[str] = []
        remaining = max(160, budget - len(fixed_tail) - 8)
        for part in parts:
            if part == fixed_tail:
                continue
            if remaining <= 0:
                break
            allowance = min(len(part), max(60, remaining // max(1, len(parts) - len(trimmed))))
            trimmed.append(part[:allowance])
            remaining -= allowance + 1
        trimmed.append(fixed_tail)
        return "\n".join(trimmed)[:budget]

    def _clean_generation(self, text: str) -> str:
        cleaned = text.strip()
        markers = ["Final Answer:", "最终回答：", "最终回答:"]
        for marker in markers:
            if marker in cleaned:
                cleaned = cleaned.split(marker, 1)[1].strip()
        if cleaned.startswith("Thinking Process:"):
            paragraphs = [part.strip() for part in cleaned.split("\n\n") if part.strip()]
            if len(paragraphs) > 1:
                cleaned = paragraphs[-1]
        return cleaned

    def _fallback_reply(self, message: str, role_card: dict[str, Any]) -> str:
        name = role_card.get("name", "本地角色")
        persona = role_card.get("persona", "")
        if self._load_error:
            return (
                f"我是{name}，我已收到你的话：{message}\n"
                f"当前本地模型没有成功加载：{self.load_error_hint()}。"
                "如果要恢复真实推理，请先增大 Windows 虚拟内存/页面文件，或关闭占用内存较高的软件后重启本程序。"
            )
        if "你是谁" in message or "介绍" in message:
            return f"我是{name}。{persona} 当前没有加载本地模型权重，所以我先用演示模式回答。"
        return (
            f"我是{name}，我已收到你的话：{message}\n"
            "当前处于演示推理模式；当 `models/qwen3-1.7b` 准备好后，"
            "这里会自动切换为本地 Qwen3-1.7B 推理。"
        )


def export_chat_sample(path: Path, messages: list[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(messages, ensure_ascii=False, indent=2), encoding="utf-8")
