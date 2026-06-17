"""Network helpers for downloading model assets."""

from __future__ import annotations

from pathlib import Path

from .app_paths import get_paths


def check_huggingface_connection(timeout: int = 10) -> bool:
    import requests

    try:
        response = requests.get("https://huggingface.co", timeout=timeout)
        return response.status_code < 500
    except requests.RequestException:
        return False


def download_base_model(repo_id: str = "Qwen/Qwen3-1.7B", local_dir: Path | None = None) -> Path:
    from huggingface_hub import snapshot_download

    target = local_dir or get_paths().model_dir / "qwen3-1.7b"
    target.mkdir(parents=True, exist_ok=True)
    snapshot_download(repo_id=repo_id, local_dir=str(target), local_dir_use_symlinks=False)
    return target


def download_gguf_model(
    repo_id: str = "jc-builds/Qwen3.5-4B-Q4_K_M-GGUF",
    filename: str = "Qwen3.5-4B-Q4_K_M.gguf",
    local_dir: Path | None = None,
) -> Path:
    from huggingface_hub import hf_hub_download

    target = local_dir or get_paths().model_dir
    target.mkdir(parents=True, exist_ok=True)
    downloaded = hf_hub_download(repo_id=repo_id, filename=filename, local_dir=str(target))
    return Path(downloaded)
