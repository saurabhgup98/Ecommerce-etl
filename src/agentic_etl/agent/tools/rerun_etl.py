"""Tool: re-run the ETL for one load date (after a repair)."""

from __future__ import annotations

from pathlib import Path

from agentic_etl.pipelines.etl import EtlResult, run_etl


def rerun_etl_date(
    load_date: str,
    *,
    raw_base: Path | None = None,
    db_file: Path | None = None,
) -> EtlResult:
    return run_etl(load_date, raw_base=raw_base, db_file=db_file)
