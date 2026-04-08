"""Append one metrics row to benchmarks/results.csv (auto-resolved %, MTTD, MTTR — §14)."""

from __future__ import annotations

import csv
import time
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from typing import Any


def _ensure_header(path: Path) -> None:
    if path.exists():
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(
            [
                "ts_utc",
                "scenario_id",
                "resolved_auto",
                "escalated",
                "seconds_to_incident",
                "seconds_to_verify_pass",
            ],
        )


def record_run(
    *,
    scenario_id: str,
    resolved_auto: bool,
    escalated: bool,
    started_monotonic: float,
    incident_at_monotonic: float | None,
    verify_pass_monotonic: float | None,
    results_path: Path | None = None,
) -> None:
    """``started_monotonic`` = time.monotonic() at pipeline start; others optional."""
    root = Path(__file__).resolve().parents[3]
    path = results_path or (root / "benchmarks" / "results.csv")
    _ensure_header(path)
    now = datetime.now(UTC).replace(microsecond=0).isoformat()
    mttd = (
        round(incident_at_monotonic - started_monotonic, 3)
        if incident_at_monotonic is not None
        else ""
    )
    mttr = (
        round(verify_pass_monotonic - incident_at_monotonic, 3)
        if incident_at_monotonic is not None and verify_pass_monotonic is not None
        else ""
    )
    with path.open("a", newline="", encoding="utf-8") as f:
        csv.writer(f).writerow(
            [now, scenario_id, int(resolved_auto), int(escalated), mttd, mttr],
        )


def timed_self_heal_scenario(
    scenario_id: str,
    run_repair_fn: Callable[[], Any],
    *,
    results_path: Path | None = None,
) -> None:
    """No-arg callable; return value must expose first, second, repaired, escalated."""
    t0 = time.monotonic()
    out = run_repair_fn()
    t1 = time.monotonic()
    resolved = bool(out.repaired and out.second is not None and out.second.ok)
    escalated = bool(out.escalated)
    incident_at = None if out.first.ok else t0 + 0.001
    verify_at = t1 if resolved else None
    record_run(
        scenario_id=scenario_id,
        resolved_auto=resolved,
        escalated=escalated,
        started_monotonic=t0,
        incident_at_monotonic=incident_at,
        verify_pass_monotonic=verify_at,
        results_path=results_path,
    )
