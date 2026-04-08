"""Validate DataFrames and return structured errors for the agent layer."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

import pandas as pd
from pandera.errors import SchemaErrors

from agentic_etl.quality.pandera_schemas import order_items_schema, orders_schema, products_schema


@dataclass
class ValidationReport:
    ok: bool
    dataset: str
    errors: list[dict[str, Any]] = field(default_factory=list)
    failure_cases: pd.DataFrame | None = None


def _schema_errors_to_records(err: SchemaErrors) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for e in err.schema_errors:
        out.append(
            {
                "message": str(e),
                "column": getattr(e, "column_name", None),
                "check": str(e.check) if getattr(e, "check", None) is not None else None,
                "reason_code": getattr(e, "reason_code", None),
            }
        )
    return out


def validate_products(df: pd.DataFrame) -> ValidationReport:
    try:
        products_schema.validate(df, lazy=True)
        return ValidationReport(ok=True, dataset="products")
    except SchemaErrors as e:
        return ValidationReport(
            ok=False,
            dataset="products",
            errors=_schema_errors_to_records(e),
            failure_cases=e.failure_cases,
        )


def validate_orders(df: pd.DataFrame) -> ValidationReport:
    try:
        orders_schema.validate(df, lazy=True)
        return ValidationReport(ok=True, dataset="orders")
    except SchemaErrors as e:
        return ValidationReport(
            ok=False,
            dataset="orders",
            errors=_schema_errors_to_records(e),
            failure_cases=e.failure_cases,
        )


def validate_order_items(df: pd.DataFrame) -> ValidationReport:
    try:
        order_items_schema.validate(df, lazy=True)
        return ValidationReport(ok=True, dataset="order_items")
    except SchemaErrors as e:
        return ValidationReport(
            ok=False,
            dataset="order_items",
            errors=_schema_errors_to_records(e),
            failure_cases=e.failure_cases,
        )
