"""Read automation policy from guardrails.yaml (§11)."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from agentic_etl.config import load_guardrails


def automation_settings(
    config_path: Path | None = None,
    cfg: dict[str, Any] | None = None,
) -> tuple[bool, float, frozenset[str]]:
    """
    Returns (dry_run, min_confidence_auto_fix, allowed_tools).
    """
    data = cfg if cfg is not None else load_guardrails(config_path)
    auto = data["automation"]
    dry = bool(auto.get("dry_run", False))
    min_conf = float(auto["min_confidence_auto_fix"])
    tools = frozenset(auto.get("allow_tools", []))
    return dry, min_conf, tools


def tool_allowed(name: str, allowed: frozenset[str]) -> bool:
    return name in allowed


def llm_settings(
    config_path: Path | None = None,
    cfg: dict[str, Any] | None = None,
) -> tuple[str, int, int]:
    """Returns (model, max_steps, max_tokens) from guardrails ``llm`` section."""
    data = cfg if cfg is not None else load_guardrails(config_path)
    llm = data.get("llm") or {}
    model = str(llm.get("model", "gpt-4o-mini"))
    max_steps = int(llm.get("max_steps", 8))
    max_tokens = int(llm.get("max_tokens", 4096))
    return model, max_steps, max_tokens
