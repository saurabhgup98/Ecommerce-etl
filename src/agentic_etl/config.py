"""Load project config (paths, guardrails). Paths are relative to process CWD unless absolute."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml


def load_guardrails(config_path: Path | None = None) -> dict[str, Any]:
    path = config_path or Path("config/guardrails.yaml")
    with path.open(encoding="utf-8") as f:
        return yaml.safe_load(f)


def sqlite_path(cfg: dict[str, Any] | None = None) -> Path:
    c = cfg or load_guardrails()
    return Path(c["paths"]["sqlite_path"])


def raw_root(cfg: dict[str, Any] | None = None) -> Path:
    c = cfg or load_guardrails()
    return Path(c["paths"]["raw_root"])