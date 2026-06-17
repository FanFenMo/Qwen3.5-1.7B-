"""Portable path helpers for source and PyInstaller runs."""

from __future__ import annotations

import os
import sys
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class RuntimePaths:
    root: Path
    config_dir: Path
    data_dir: Path
    asset_dir: Path
    log_dir: Path
    model_dir: Path
    output_dir: Path
    release_dir: Path

    @property
    def db_path(self) -> Path:
        return self.data_dir / "app.db"

    @property
    def app_log_path(self) -> Path:
        return self.log_dir / "app.log"


def get_project_root() -> Path:
    env_root = os.environ.get("QWEN_ROLEBOT_HOME")
    if env_root:
        return Path(env_root).expanduser().resolve()

    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent

    return Path(__file__).resolve().parents[2]


def get_paths() -> RuntimePaths:
    root = get_project_root()
    return RuntimePaths(
        root=root,
        config_dir=root / "config",
        data_dir=root / "data",
        asset_dir=root / "assets",
        log_dir=root / "logs",
        model_dir=root / "models",
        output_dir=root / "outputs",
        release_dir=root / "release",
    )


def ensure_runtime_dirs() -> RuntimePaths:
    paths = get_paths()
    for directory in (
        paths.config_dir,
        paths.data_dir,
        paths.asset_dir,
        paths.log_dir,
        paths.model_dir,
        paths.output_dir,
    ):
        directory.mkdir(parents=True, exist_ok=True)
    (paths.data_dir / "notes").mkdir(parents=True, exist_ok=True)
    return paths


def project_path(*parts: str) -> Path:
    return get_project_root().joinpath(*parts)
