"""Persist self-heal outcomes to audit_events and incidents (§12)."""

from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path

from agentic_etl.agent.models import SelfHealResult
from agentic_etl.storage.db import connect, init_schema, insert_audit_event, patch_open_incidents


def finalize_repair(
    db: Path,
    load_date: str,
    run_id: str,
    out: SelfHealResult,
    *,
    filesystem_missing: bool = False,
    day_dir: Path | None = None,
    failure_signature: str | None = None,
    hypothesis: str | None = None,
    tool_args_json: str | None = None,
) -> SelfHealResult:
    _persist_self_heal(
        db,
        load_date,
        run_id,
        out,
        filesystem_missing=filesystem_missing,
        day_dir=day_dir,
        failure_signature=failure_signature,
        hypothesis=hypothesis,
        tool_args_json=tool_args_json,
    )
    return out


def _persist_self_heal(
    db: Path,
    load_date: str,
    run_id: str,
    out: SelfHealResult,
    *,
    filesystem_missing: bool = False,
    day_dir: Path | None = None,
    failure_signature: str | None = None,
    hypothesis: str | None = None,
    tool_args_json: str | None = None,
) -> None:
    conn = connect(db)
    try:
        init_schema(conn)
        summary = {
            "load_date": load_date,
            "run_id": run_id,
            "message": out.message,
            "repaired": out.repaired,
            "escalated": out.escalated,
            "dry_run": out.dry_run,
            "tool_used": out.tool_used,
            "first_ok": out.first.ok,
            "second_ok": out.second.ok if out.second else None,
            "failure_signature": failure_signature,
            "hypothesis": hypothesis,
        }
        insert_audit_event(
            conn,
            run_id=run_id,
            actor="system",
            message="self_heal.complete",
            payload_json=json.dumps(summary, default=str),
        )

        if filesystem_missing:
            insert_audit_event(
                conn,
                run_id=run_id,
                actor="system",
                message="self_heal.f4_missing_folder",
                payload_json=json.dumps({"path": str(day_dir) if day_dir else None}),
            )
            return

        if out.first.ok:
            return

        if out.dry_run:
            patch_open_incidents(conn, load_date, run_id=run_id, notes=out.message)
            return

        resolved_ts = datetime.now(UTC).replace(microsecond=0).isoformat()

        if out.repaired and out.second is not None and out.second.ok:
            patch_open_incidents(
                conn,
                load_date,
                status="resolved",
                resolved_at=resolved_ts,
                run_id=run_id,
                hypothesis=hypothesis,
                confidence=1.0,
                chosen_tool=out.tool_used,
                tool_args_json=tool_args_json,
                failure_signature=failure_signature,
                notes=out.message,
            )
        elif out.escalated:
            patch_open_incidents(
                conn,
                load_date,
                status="escalated",
                run_id=run_id,
                hypothesis=hypothesis,
                confidence=1.0,
                chosen_tool=out.tool_used,
                tool_args_json=tool_args_json,
                failure_signature=failure_signature,
                notes=out.message,
            )
    finally:
        conn.close()
