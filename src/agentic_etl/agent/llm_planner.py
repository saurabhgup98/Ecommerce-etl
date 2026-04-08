"""Optional LLM structured plan for repair (OpenAI). Falls back when no API key."""

from __future__ import annotations

import json
import os
from typing import Any

from pydantic import BaseModel, Field

from agentic_etl.agent.diagnose import classify_orders_failure
from agentic_etl.agent.tool_registry import TOOL_REGISTRY
from agentic_etl.pipelines.etl import EtlResult


class LLMRepairPlan(BaseModel):
    """Structured tool proposal (strict JSON from the model)."""

    hypothesis: str = Field(description="One-line root-cause hypothesis.")
    failure_signature: str = Field(description="One of F1, F2, F3, F4, UNKNOWN.")
    confidence: float = Field(ge=0.0, le=1.0)
    tool_name: str = Field(description="Primary tool before rerun_etl_date.")
    tool_arguments: dict[str, Any] = Field(default_factory=dict)


def _errors_blob(first: EtlResult) -> str:
    parts: list[dict[str, Any]] = []
    for rep in first.reports:
        if rep.ok:
            continue
        parts.append({"dataset": rep.dataset, "errors": rep.errors})
    return json.dumps(parts, default=str)[:12000]


def primary_tool_for_signature(sig: str | None) -> str | None:
    if sig is None:
        return None
    return {
        "F1": "remap_column",
        "F3": "dedupe_by_key",
        "F2": "quarantine_rows",
        "F4": "escalate",
    }.get(sig)


def plan_matches_rules(first: EtlResult, plan: LLMRepairPlan) -> bool:
    """True if LLM agrees with rule-based failure class and primary tool."""
    rule_sig = classify_orders_failure(first)
    if rule_sig is None:
        return False
    if plan.failure_signature != rule_sig:
        return False
    expected = primary_tool_for_signature(rule_sig)
    return expected is not None and plan.tool_name == expected


def propose_llm_repair_plan(
    first: EtlResult,
    *,
    model: str,
    max_tokens: int,
) -> LLMRepairPlan | None:
    """
    Call OpenAI for a structured repair plan. Returns ``None`` if ``OPENAI_API_KEY`` is unset
    or the call fails (caller should use rule-based repair only).
    """
    if not os.getenv("OPENAI_API_KEY"):
        return None

    try:
        from langchain_openai import ChatOpenAI
    except ImportError:
        return None

    tool_rows = [
        {"name": k, "risk": v.risk, "description": v.description} for k, v in TOOL_REGISTRY.items()
    ]
    tools_doc = json.dumps(tool_rows, indent=2)[:8000]

    system = (
        "You diagnose ETL validation failures for a daily e-commerce batch. "
        "Choose exactly one primary tool (before a separate rerun step). "
        "Signatures: F1 column rename on orders (total_amount vs amount_total), "
        "F2 null customer_id, F3 duplicate order_id, F4 missing raw folder (escalate). "
        "If unclear, use UNKNOWN and tool_name escalate.\n"
        f"Known tools:\n{tools_doc}"
    )
    user = f"Validation failures JSON:\n{_errors_blob(first)}"

    llm = ChatOpenAI(model=model, temperature=0, max_tokens=max_tokens)
    structured = llm.with_structured_output(LLMRepairPlan)
    raw = structured.invoke(  # type: ignore[no-untyped-call]
        [
            {"role": "system", "content": system},
            {"role": "user", "content": user},
        ],
    )
    if isinstance(raw, LLMRepairPlan):
        return raw
    if isinstance(raw, dict):
        return LLMRepairPlan.model_validate(raw)
    return None
