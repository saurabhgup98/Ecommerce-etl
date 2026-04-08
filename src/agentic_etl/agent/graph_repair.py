"""LangGraph repair flow: observe → optional LLM plan → act/verify → persist (§9)."""

from __future__ import annotations

import json
import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal

from langgraph.graph import END, StateGraph

from agentic_etl.agent.llm_planner import (
    LLMRepairPlan,
    plan_matches_rules,
    propose_llm_repair_plan,
)
from agentic_etl.agent.models import SelfHealResult
from agentic_etl.agent.policy import automation_settings, llm_settings
from agentic_etl.agent.repair_audit import finalize_repair
from agentic_etl.agent.repair_flow import repair_after_failed_first, run_first_etl_only
from agentic_etl.config import load_guardrails, raw_root, sqlite_path
from agentic_etl.pipelines.etl import EtlResult
from agentic_etl.quality.validate import ValidationReport
from agentic_etl.storage.db import connect, init_schema, insert_audit_event


@dataclass
class RepairGraphContext:
    load_date: str
    run_id: str
    base: Path
    db: Path
    cfg: dict[str, Any]
    dry_run: bool
    min_conf: float
    allowed: frozenset[str]
    use_llm: bool
    llm_strict: bool
    day_dir: Path | None = None
    filesystem_missing: bool = False
    first: EtlResult | None = None
    self_heal_out: SelfHealResult | None = None
    fsig: str | None = None
    hyp: str | None = None
    targs: str | None = None
    llm_plan: LLMRepairPlan | None = None
    llm_plan_rejected: bool = False
    skip_rule_repair: bool = False


def _observe(state: dict) -> dict:
    ctx: RepairGraphContext = state["ctx"]
    ctx.day_dir = ctx.base / ctx.load_date
    if not ctx.day_dir.is_dir():
        ctx.filesystem_missing = True
        ctx.self_heal_out = SelfHealResult(
            first=EtlResult(
                load_date=ctx.load_date,
                reports=[
                    ValidationReport(
                        ok=False,
                        dataset="_filesystem",
                        errors=[{"message": f"Missing raw folder: {ctx.day_dir}"}],
                    )
                ],
                rows_loaded={},
            ),
            second=None,
            repaired=False,
            tool_used=None,
            dry_run=ctx.dry_run,
            escalated=True,
            message="F4: missing daily raw folder; cannot auto-fix (escalate).",
        )
        ctx.fsig = "F4"
        ctx.hyp = "Daily raw folder missing; no data to load."
        return {"ctx": ctx}

    ctx.first = run_first_etl_only(ctx.load_date, raw_base=ctx.base, db_file=ctx.db)
    if ctx.first.ok:
        ctx.self_heal_out = SelfHealResult(
            first=ctx.first,
            second=None,
            repaired=False,
            tool_used=None,
            dry_run=ctx.dry_run,
            escalated=False,
            message="ETL passed on first run.",
        )
    return {"ctx": ctx}


def _route_after_observe(state: dict) -> Literal["finalize", "llm", "repair"]:
    ctx: RepairGraphContext = state["ctx"]
    if ctx.self_heal_out is not None:
        return "finalize"
    if ctx.use_llm:
        return "llm"
    return "repair"


def _llm_plan(state: dict) -> dict:
    ctx: RepairGraphContext = state["ctx"]
    assert ctx.first is not None
    model, _steps, max_tok = llm_settings(cfg=ctx.cfg)

    plan = propose_llm_repair_plan(ctx.first, model=model, max_tokens=max_tok)
    ctx.llm_plan = plan

    conn = connect(ctx.db)
    try:
        init_schema(conn)
        payload: dict[str, Any] = {"load_date": ctx.load_date}
        if plan is not None:
            payload["plan"] = plan.model_dump()
        else:
            payload["plan"] = None
            payload["note"] = "no_api_key_or_failed"
        insert_audit_event(
            conn,
            run_id=ctx.run_id,
            actor="agent",
            message="agent.llm_plan",
            payload_json=json.dumps(payload, default=str),
        )
    finally:
        conn.close()

    if ctx.llm_strict and plan is not None and not plan_matches_rules(ctx.first, plan):
        ctx.llm_plan_rejected = True
        ctx.skip_rule_repair = True
        ctx.self_heal_out = SelfHealResult(
            first=ctx.first,
            second=None,
            repaired=False,
            tool_used=None,
            dry_run=ctx.dry_run,
            escalated=True,
            message="LLM plan disagreed with rule-based diagnosis (strict mode); escalate.",
        )
        ctx.fsig = plan.failure_signature
        ctx.hyp = plan.hypothesis
        ctx.targs = json.dumps(plan.tool_arguments, default=str)

    return {"ctx": ctx}


def _route_after_llm(state: dict) -> Literal["finalize", "repair"]:
    ctx: RepairGraphContext = state["ctx"]
    if ctx.skip_rule_repair:
        return "finalize"
    return "repair"


def _repair(state: dict) -> dict:
    ctx: RepairGraphContext = state["ctx"]
    assert ctx.first is not None
    out, fsig, hyp, targs = repair_after_failed_first(
        ctx.first,
        ctx.load_date,
        base=ctx.base,
        db=ctx.db,
        dry_run=ctx.dry_run,
        min_conf=ctx.min_conf,
        allowed=ctx.allowed,
    )
    ctx.self_heal_out = out
    ctx.fsig = fsig
    ctx.hyp = hyp
    ctx.targs = targs
    return state


def _finalize(state: dict) -> dict:
    ctx: RepairGraphContext = state["ctx"]
    assert ctx.self_heal_out is not None
    finalize_repair(
        ctx.db,
        ctx.load_date,
        ctx.run_id,
        ctx.self_heal_out,
        filesystem_missing=ctx.filesystem_missing,
        day_dir=ctx.day_dir,
        failure_signature=ctx.fsig,
        hypothesis=ctx.hyp,
        tool_args_json=ctx.targs,
    )
    return {"ctx": ctx}


def build_repair_graph() -> Any:
    g = StateGraph(dict)
    g.add_node("observe", _observe)
    g.add_node("llm_plan", _llm_plan)
    g.add_node("repair", _repair)
    g.add_node("finalize", _finalize)
    g.set_entry_point("observe")
    g.add_conditional_edges(
        "observe",
        _route_after_observe,
        {"finalize": "finalize", "llm": "llm_plan", "repair": "repair"},
    )
    g.add_conditional_edges(
        "llm_plan",
        _route_after_llm,
        {"finalize": "finalize", "repair": "repair"},
    )
    g.add_edge("repair", "finalize")
    g.add_edge("finalize", END)
    return g.compile()


def run_etl_with_graph_repair(
    load_date: str,
    *,
    raw_base: Path | None = None,
    db_file: Path | None = None,
    guardrails_file: Path | None = None,
    use_llm: bool = False,
    llm_strict: bool = False,
) -> SelfHealResult:
    """
    Same outcomes as rule-based repair by default; optional LLM plan is audited.
    With ``llm_strict=True``, a plan that disagrees with rule classification escalates
    without applying rule repair.
    """
    run_id = str(uuid.uuid4())
    cfg = load_guardrails(guardrails_file)
    base = raw_base or raw_root(cfg)
    db = db_file or sqlite_path(cfg)
    dry_run, min_conf, allowed = automation_settings(cfg=cfg)

    ctx = RepairGraphContext(
        load_date=load_date,
        run_id=run_id,
        base=base,
        db=db,
        cfg=cfg,
        dry_run=dry_run,
        min_conf=min_conf,
        allowed=allowed,
        use_llm=use_llm,
        llm_strict=llm_strict,
    )
    graph = build_repair_graph()
    graph.invoke({"ctx": ctx})
    assert ctx.self_heal_out is not None
    return ctx.self_heal_out
