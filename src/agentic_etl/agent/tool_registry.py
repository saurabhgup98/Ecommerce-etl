"""Tool metadata: JSON arg shapes and risk levels (§9.2)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Literal

RiskLevel = Literal["low", "medium", "high"]


@dataclass(frozen=True)
class ToolSpec:
    name: str
    description: str
    risk: RiskLevel
    idempotency: str
    args_schema: dict[str, Any]


TOOL_REGISTRY: dict[str, ToolSpec] = {
    "remap_column": ToolSpec(
        name="remap_column",
        description="Rename a column in a raw CSV (e.g. amount_total → total_amount).",
        risk="low",
        idempotency="Re-running with same mapping is safe if column already correct.",
        args_schema={
            "type": "object",
            "properties": {
                "csv": {"type": "string", "description": "Filename under the date folder"},
                "from": {"type": "string"},
                "to": {"type": "string"},
            },
            "required": ["csv", "from", "to"],
        },
    ),
    "quarantine_rows": ToolSpec(
        name="quarantine_rows",
        description="Move orders with null/empty customer_id to quarantine_orders and trim items.",
        risk="low",
        idempotency="Re-run may no-op if no bad rows remain.",
        args_schema={
            "type": "object",
            "properties": {
                "dataset": {"type": "string", "enum": ["orders"]},
                "column": {"type": "string", "enum": ["customer_id"]},
            },
            "required": ["dataset", "column"],
        },
    ),
    "dedupe_by_key": ToolSpec(
        name="dedupe_by_key",
        description="Remove duplicate rows in orders.csv / order_items.csv by configured keys.",
        risk="medium",
        idempotency="Second run keeps first row per key.",
        args_schema={
            "type": "object",
            "properties": {
                "orders_key": {"type": "string"},
                "items_key": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["orders_key"],
        },
    ),
    "rerun_etl_date": ToolSpec(
        name="rerun_etl_date",
        description="Re-validate and load one business date after raw files changed.",
        risk="low",
        idempotency="Idempotent replace for that load_date slice.",
        args_schema={
            "type": "object",
            "properties": {"load_date": {"type": "string", "pattern": r"^\d{4}-\d{2}-\d{2}$"}},
            "required": ["load_date"],
        },
    ),
    "escalate": ToolSpec(
        name="escalate",
        description="Stop automated repair; human or external process required.",
        risk="low",
        idempotency="N/A",
        args_schema={
            "type": "object",
            "properties": {"reason": {"type": "string"}},
            "required": ["reason"],
        },
    ),
}


def tool_specs_for_llm() -> list[dict[str, Any]]:
    """Compact tool list for LLM system prompts."""
    return [
        {
            "name": s.name,
            "description": s.description,
            "risk": s.risk,
            "args_schema": s.args_schema,
        }
        for s in TOOL_REGISTRY.values()
    ]
