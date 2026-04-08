"""Rule-based failure signatures from validation reports (F1–F3 on orders)."""

from __future__ import annotations

import json
from typing import Literal

from agentic_etl.pipelines.etl import EtlResult
from agentic_etl.quality.validate import ValidationReport

FailureSig = Literal["F1", "F2", "F3"]


def looks_like_f1_orders_rename(rep: ValidationReport) -> bool:
    if rep.ok or rep.dataset != "orders":
        return False
    blob = json.dumps(rep.errors, default=str).lower()
    return "amount_total" in blob and "total_amount" in blob


def looks_like_f2_null_customer(rep: ValidationReport) -> bool:
    if rep.ok or rep.dataset != "orders":
        return False
    if rep.failure_cases is not None and not rep.failure_cases.empty:
        cols = [str(c).lower() for c in rep.failure_cases.columns]
        if any("customer" in c for c in cols):
            return True
    blob = json.dumps(rep.errors, default=str).lower()
    if "customer_id" not in blob:
        return False
    return any(
        x in blob
        for x in (
            "null",
            "nan",
            "missing",
            "not null",
            "non_null",
            "field_not_null",
        )
    )


def looks_like_f3_duplicate_order(rep: ValidationReport) -> bool:
    if rep.ok or rep.dataset != "orders":
        return False
    blob = json.dumps(rep.errors, default=str).lower()
    if "duplicate" in blob:
        return True
    return "unique" in blob


def classify_orders_failure(first: EtlResult) -> FailureSig | None:
    """Match first failing pattern in priority order F1 → F3 → F2 (same as repair router)."""
    if first.ok:
        return None
    orders_rep = next((r for r in first.reports if r.dataset == "orders"), None)
    if not orders_rep:
        return None
    if looks_like_f1_orders_rename(orders_rep):
        return "F1"
    if looks_like_f3_duplicate_order(orders_rep):
        return "F3"
    if looks_like_f2_null_customer(orders_rep):
        return "F2"
    return None


def orders_report(first: EtlResult) -> ValidationReport | None:
    return next((r for r in first.reports if r.dataset == "orders"), None)
