"""Configuration loader for AutoCut pipeline."""

from __future__ import annotations

import os
import sys
from pathlib import Path
from typing import Any
import yaml
from dotenv import load_dotenv


def _resolve_repo_root() -> Path:
    env_root = os.getenv("AUTOCUT_ROOT", "").strip()
    if env_root and Path(env_root).exists():
        return Path(env_root)
    if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
        return Path(sys._MEIPASS)  # type: ignore[attr-defined]
    return Path(__file__).resolve().parents[2]


REPO_ROOT = _resolve_repo_root()
DEFAULT_CONFIG_PATH = REPO_ROOT / "config" / "default.yaml"
DEFAULT_SKILL_PATH = REPO_ROOT / "config" / "director_skill.md"


def _resolve_env_path() -> Path:
    env_file = os.getenv("AUTOCUT_ENV_FILE", "").strip()
    if env_file:
        return Path(env_file)
    return REPO_ROOT / ".env"


def load_config(config_path: str | Path | None = None) -> dict[str, Any]:
    load_dotenv(_resolve_env_path(), override=False)
    path = Path(config_path) if config_path else DEFAULT_CONFIG_PATH
    with open(path, "r", encoding="utf-8") as f:
        cfg = yaml.safe_load(f) or {}
    return cfg


def load_director_skill(skill_path: str | Path | None = None) -> str:
    path = Path(skill_path) if skill_path else DEFAULT_SKILL_PATH
    if path.exists():
        return path.read_text(encoding="utf-8")
    return ""
