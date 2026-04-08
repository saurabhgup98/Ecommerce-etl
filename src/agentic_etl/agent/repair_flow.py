"""Repair attempts after a failed ETL run (shared by rule-based CLI and LangGraph)."""

from __future__ import annotations

import json
from pathlib import Path

from agentic_etl.agent.diagnose import (
    looks_like_f1_orders_rename,
    looks_like_f2_null_customer,
    looks_like_f3_duplicate_order,
    orders_report,
)
from agentic_etl.agent.models import SelfHealResult
from agentic_etl.agent.policy import tool_allowed
from agentic_etl.agent.tools.dedupe_by_key import dedupe_orders_csv
from agentic_etl.agent.tools.quarantine_rows import quarantine_null_customer_orders
from agentic_etl.agent.tools.remap_column import remap_column_csv
from agentic_etl.agent.tools.rerun_etl import rerun_etl_date
from agentic_etl.pipelines.etl import EtlResult, run_etl


def _need_rerun_tools(allowed: frozenset[str]) -> bool:
    return tool_allowed("rerun_etl_date", allowed)


def _confidence_ok(min_conf: float) -> bool:
    return 1.0 >= min_conf


def repair_after_failed_first(
    first: EtlResult,
    load_date: str,
    *,
    base: Path,
    db: Path,
    dry_run: bool,
    min_conf: float,
    allowed: frozenset[str],
) -> tuple[SelfHealResult, str | None, str | None, str | None]:
    """
    Apply F1 → F3 → F2 repair routing. Returns
    (result, failure_signature, hypothesis, tool_args_json) for persistence.
    """
    orders_rep = orders_report(first)

    if orders_rep and looks_like_f1_orders_rename(orders_rep):
        if not tool_allowed("remap_column", allowed) or not _need_rerun_tools(allowed):
            out = SelfHealResult(
                first=first,
                second=None,
                repaired=False,
                tool_used=None,
                dry_run=dry_run,
                escalated=True,
                message="F1 detected but remap_column/rerun_etl_date not allowed.",
            )
            return (
                out,
                "F1",
                "Schema drift: total_amount renamed upstream.",
                None,
            )
        if not _confidence_ok(min_conf):
            out = SelfHealResult(
                first=first,
                second=None,
                repaired=False,
                tool_used=None,
                dry_run=dry_run,
                escalated=True,
                message=f"Confidence below min_confidence_auto_fix ({min_conf}).",
            )
            return out, "F1", "Schema drift on orders (confidence gate failed).", None
        if dry_run:
            out = SelfHealResult(
                first=first,
                second=None,
                repaired=False,
                tool_used=None,
                dry_run=True,
                escalated=False,
                message=(
                    "dry_run: would remap amount_total -> total_amount on orders.csv "
                    "and rerun ETL."
                ),
            )
            return (
                out,
                "F1",
                "Would apply remap_column then rerun_etl_date.",
                json.dumps({"csv": "orders.csv", "from": "amount_total", "to": "total_amount"}),
            )
        remap_column_csv(
            base / load_date,
            "orders.csv",
            old_name="amount_total",
            new_name="total_amount",
        )
        second = rerun_etl_date(load_date, raw_base=base, db_file=db)
        ok2 = second.ok
        out = SelfHealResult(
            first=first,
            second=second,
            repaired=True,
            tool_used="remap_column+rerun_etl_date",
            dry_run=False,
            escalated=not ok2,
            message=(
                "Applied remap_column and re-ran ETL successfully."
                if ok2
                else "Applied remap_column but second ETL still failed; escalate."
            ),
        )
        return (
            out,
            "F1",
            "Upstream renamed total_amount to amount_total; remapped in raw CSV.",
            json.dumps({"csv": "orders.csv", "from": "amount_total", "to": "total_amount"}),
        )

    if orders_rep and looks_like_f3_duplicate_order(orders_rep):
        if not tool_allowed("dedupe_by_key", allowed) or not _need_rerun_tools(allowed):
            out = SelfHealResult(
                first=first,
                second=None,
                repaired=False,
                tool_used=None,
                dry_run=dry_run,
                escalated=True,
                message="F3 detected but dedupe_by_key/rerun_etl_date not allowed.",
            )
            return out, "F3", "Duplicate order_id rows in orders export.", None
        if not _confidence_ok(min_conf):
            out = SelfHealResult(
                first=first,
                second=None,
                repaired=False,
                tool_used=None,
                dry_run=dry_run,
                escalated=True,
                message=f"Confidence below min_confidence_auto_fix ({min_conf}).",
            )
            return out, "F3", None, None
        if dry_run:
            out = SelfHealResult(
                first=first,
                second=None,
                repaired=False,
                tool_used=None,
                dry_run=True,
                escalated=False,
                message="dry_run: would dedupe orders.csv / order_items.csv and rerun ETL.",
            )
            return (
                out,
                "F3",
                "Would dedupe_by_key on order_id then rerun_etl_date.",
                None,
            )
        dedupe_orders_csv(base / load_date, keep="first")
        second = rerun_etl_date(load_date, raw_base=base, db_file=db)
        ok2 = second.ok
        out = SelfHealResult(
            first=first,
            second=second,
            repaired=True,
            tool_used="dedupe_by_key+rerun_etl_date",
            dry_run=False,
            escalated=not ok2,
            message=(
                "Applied dedupe_by_key and re-ran ETL successfully."
                if ok2
                else "Applied dedupe_by_key but second ETL still failed; escalate."
            ),
        )
        return (
            out,
            "F3",
            "Removed duplicate order_id rows (keep first).",
            json.dumps(
                {"orders_key": "order_id", "items_key": ["order_id", "product_id"]},
            ),
        )

    if orders_rep and looks_like_f2_null_customer(orders_rep):
        if not tool_allowed("quarantine_rows", allowed) or not _need_rerun_tools(allowed):
            out = SelfHealResult(
                first=first,
                second=None,
                repaired=False,
                tool_used=None,
                dry_run=dry_run,
                escalated=True,
                message="F2 detected but quarantine_rows/rerun_etl_date not allowed.",
            )
            return out, "F2", "Null or empty customer_id on some orders.", None
        if not _confidence_ok(min_conf):
            out = SelfHealResult(
                first=first,
                second=None,
                repaired=False,
                tool_used=None,
                dry_run=dry_run,
                escalated=True,
                message=f"Confidence below min_confidence_auto_fix ({min_conf}).",
            )
            return out, "F2", None, None
        if dry_run:
            out = SelfHealResult(
                first=first,
                second=None,
                repaired=False,
                tool_used=None,
                dry_run=True,
                escalated=False,
                message=(
                    "dry_run: would quarantine orders with null/empty customer_id "
                    "and rerun ETL."
                ),
            )
            return (
                out,
                "F2",
                "Would quarantine_rows for null customer_id then rerun_etl_date.",
                None,
            )
        n_o, n_i = quarantine_null_customer_orders(base / load_date, load_date, db)
        if n_o == 0:
            out = SelfHealResult(
                first=first,
                second=None,
                repaired=False,
                tool_used=None,
                dry_run=False,
                escalated=True,
                message="F2 suspected but no null customer rows found on disk; escalate.",
            )
            return out, "F2", None, None
        second = rerun_etl_date(load_date, raw_base=base, db_file=db)
        ok2 = second.ok
        out = SelfHealResult(
            first=first,
            second=second,
            repaired=True,
            tool_used="quarantine_rows+rerun_etl_date",
            dry_run=False,
            escalated=not ok2,
            message=(
                f"Quarantined {n_o} order row(s), removed {n_i} order_item row(s); "
                "re-ran ETL successfully."
                if ok2
                else "Quarantined rows but second ETL still failed; escalate."
            ),
        )
        return (
            out,
            "F2",
            "Quarantined orders with null/empty customer_id; trimmed order_items.",
            json.dumps({"quarantined_orders": n_o, "removed_order_items": n_i}),
        )

    out = SelfHealResult(
        first=first,
        second=None,
        repaired=False,
        tool_used=None,
        dry_run=dry_run,
        escalated=True,
        message="No automated repair matched; escalate.",
    )
    return out, None, None, None


def run_first_etl_only(
    load_date: str,
    *,
    raw_base: Path,
    db_file: Path,
) -> EtlResult:
    """Run ETL; raises FileNotFoundError if raw folder missing."""
    return run_etl(load_date, raw_base=raw_base, db_file=db_file)
