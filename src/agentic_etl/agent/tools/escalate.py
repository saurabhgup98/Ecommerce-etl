"""Tool: explicit no-fix escalation (audit-friendly)."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class EscalateResult:
    reason: str


def escalate(reason: str) -> EscalateResult:
    return EscalateResult(reason=reason)
