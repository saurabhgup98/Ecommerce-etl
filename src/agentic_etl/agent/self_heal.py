"""Rule-based self-heal: F1/F2/F3 repairs + F4 escalate (guardrails-aware)."""

from __future__ import annotations

import uuid
from pathlib import Path

from agentic_etl.agent.diagnose import (
    classify_orders_failure,
    looks_like_f1_orders_rename,
    looks_like_f2_null_customer,
    looks_like_f3_duplicate_order,
)
from agentic_etl.agent.models import SelfHealResult
from agentic_etl.agent.policy import automation_settings
from agentic_etl.agent.repair_audit import finalize_repair
from agentic_etl.agent.repair_flow import repair_after_failed_first, run_first_etl_only
from agentic_etl.config import load_guardrails, raw_root, sqlite_path
from agentic_etl.pipelines.etl import EtlResult
from agentic_etl.quality.validate import ValidationReport

__all__ = [
    "SelfHealResult",
    "classify_orders_failure",
    "looks_like_f1_orders_rename",
    "looks_like_f2_null_customer",
    "looks_like_f3_duplicate_order",
    "run_etl_with_auto_repair",
    "run_etl_with_f1_repair",
]


def run_etl_with_auto_repair(
    load_date: str,
    *,
    raw_base: Path | None = None,
    db_file: Path | None = None,
    guardrails_file: Path | None = None,
) -> SelfHealResult:
    """
    Run ETL; on failure try rule-based repairs in order: **F1** (column remap), **F3** (dedupe),
    **F2** (quarantine bad orders). **F4** (missing folder) escalates immediately.
    Persists **audit_events** and patches open **incidents** (§12).
    """
    run_id = str(uuid.uuid4())
    cfg = load_guardrails(guardrails_file)
    base = raw_base or raw_root(cfg)
    db = db_file or sqlite_path(cfg)
    day_dir = base / load_date
    dry_run, min_conf, allowed = automation_settings(cfg=cfg)

    if not day_dir.is_dir():
        out = SelfHealResult(
            first=EtlResult(
                load_date=load_date,
                reports=[
                    ValidationReport(
                        ok=False,
                        dataset="_filesystem",
                        errors=[{"message": f"Missing raw folder: {day_dir}"}],
                    )
                ],
                rows_loaded={},
            ),
            second=None,
            repaired=False,
            tool_used=None,
            dry_run=dry_run,
            escalated=True,
            message="F4: missing daily raw folder; cannot auto-fix (escalate).",
        )
        return finalize_repair(
            db,
            load_date,
            run_id,
            out,
            filesystem_missing=True,
            day_dir=day_dir,
            failure_signature="F4",
            hypothesis="Daily raw folder missing; no data to load.",
        )

    first = run_first_etl_only(load_date, raw_base=base, db_file=db)
    if first.ok:
        out = SelfHealResult(
            first=first,
            second=None,
            repaired=False,
            tool_used=None,
            dry_run=dry_run,
            escalated=False,
            message="ETL passed on first run.",
        )
        return finalize_repair(db, load_date, run_id, out)

    out, fsig, hyp, targs = repair_after_failed_first(
        first,
        load_date,
        base=base,
        db=db,
        dry_run=dry_run,
        min_conf=min_conf,
        allowed=allowed,
    )
    return finalize_repair(
        db,
        load_date,
        run_id,
        out,
        failure_signature=fsig,
        hypothesis=hyp,
        tool_args_json=targs,
    )


def run_etl_with_f1_repair(
    load_date: str,
    *,
    raw_base: Path | None = None,
    db_file: Path | None = None,
    guardrails_file: Path | None = None,
) -> SelfHealResult:
    """Backward-compatible alias for :func:`run_etl_with_auto_repair`."""
    return run_etl_with_auto_repair(
        load_date,
        raw_base=raw_base,
        db_file=db_file,
        guardrails_file=guardrails_file,
    )
