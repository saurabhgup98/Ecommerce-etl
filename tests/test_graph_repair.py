from __future__ import annotations

from pathlib import Path

from agentic_etl.agent.graph_repair import run_etl_with_graph_repair
from agentic_etl.agent.self_heal import run_etl_with_auto_repair
from agentic_etl.pipelines.failures import inject_f1_schema_rename
from agentic_etl.pipelines.generate import generate_for_date


def test_graph_repair_matches_rules_f1(tmp_path: Path) -> None:
    raw = tmp_path / "raw"
    db = tmp_path / "pipeline.db"
    date = "2026-07-01"
    day_dir = generate_for_date(date, out_root=raw, seed=7, n_orders=5, n_products=2)
    inject_f1_schema_rename(day_dir)

    rule = run_etl_with_auto_repair(date, raw_base=raw, db_file=db)
    raw2 = tmp_path / "raw2"
    db2 = tmp_path / "pipeline2.db"
    day2 = generate_for_date(date, out_root=raw2, seed=7, n_orders=5, n_products=2)
    inject_f1_schema_rename(day2)

    graph = run_etl_with_graph_repair(date, raw_base=raw2, db_file=db2, use_llm=False)

    assert graph.repaired == rule.repaired
    assert graph.escalated == rule.escalated
    assert graph.second is not None and graph.second.ok
    assert rule.second is not None and rule.second.ok
