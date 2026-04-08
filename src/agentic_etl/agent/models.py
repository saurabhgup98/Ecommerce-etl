"""Shared datatypes for self-heal and LangGraph repair."""

from __future__ import annotations

from dataclasses import dataclass

from agentic_etl.pipelines.etl import EtlResult


@dataclass
class SelfHealResult:
    first: EtlResult
    second: EtlResult | None
    repaired: bool
    tool_used: str | None
    dry_run: bool
    escalated: bool
    message: str
