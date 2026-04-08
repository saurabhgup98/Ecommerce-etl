from __future__ import annotations

import sqlite3
from pathlib import Path

import pandas as pd
import yaml

from agentic_etl.agent.self_heal import run_etl_with_auto_repair, run_etl_with_f1_repair
from agentic_etl.pipelines.failures import (
    inject_f1_schema_rename,
    inject_f2_null_customer_spike,
    inject_f3_duplicate_order_rows,
    inject_f4_remove_date_folder,
)
from agentic_etl.pipelines.generate import generate_for_date


def test_f1_repair_writes_audit_and_resolves_incidents(tmp_path: Path) -> None:
    raw = tmp_path / "raw"
    db = tmp_path / "pipeline.db"
    date = "2026-06-01"
    day_dir = generate_for_date(date, out_root=raw, seed=5, n_orders=4, n_products=2)
    inject_f1_schema_rename(day_dir)

    run_etl_with_auto_repair(date, raw_base=raw, db_file=db)

    conn = sqlite3.connect(db)
    try:
        n_audit = conn.execute("SELECT COUNT(*) FROM audit_events").fetchone()[0]
        assert n_audit >= 1
        statuses = conn.execute(
            "SELECT status, failure_signature FROM incidents WHERE load_date = ?",
            (date,),
        ).fetchall()
    finally:
        conn.close()

    assert any(s[0] == "resolved" for s in statuses)
    assert any(s[1] == "F1" for s in statuses)


def test_f1_self_heal_repairs_and_loads(tmp_path: Path) -> None:
    raw = tmp_path / "raw"
    db = tmp_path / "pipeline.db"
    date = "2026-05-01"
    day_dir = generate_for_date(date, out_root=raw, seed=3, n_orders=5, n_products=3)
    inject_f1_schema_rename(day_dir)

    shr = run_etl_with_f1_repair(date, raw_base=raw, db_file=db)
    assert shr.repaired
    assert shr.second is not None
    assert shr.second.ok
    assert shr.second.rows_loaded["orders"] == 5


def test_invalid_status_does_not_auto_repair(tmp_path: Path) -> None:
    raw = tmp_path / "raw"
    db = tmp_path / "pipeline.db"
    day = raw / "2026-05-02"
    day.mkdir(parents=True)
    pd.DataFrame(
        [{"product_id": "P0001", "name": "X", "category": "electronics", "list_price": 10.0}]
    ).to_csv(day / "products.csv", index=False)
    pd.DataFrame(
        [
            {
                "order_id": "O-1",
                "customer_id": "C1",
                "order_ts": "2026-05-02T12:00:00",
                "status": "invalid_status",
                "total_amount": 10.0,
                "currency": "INR",
            }
        ]
    ).to_csv(day / "orders.csv", index=False)
    pd.DataFrame(
        [{"order_id": "O-1", "product_id": "P0001", "qty": 1, "unit_price": 10.0}]
    ).to_csv(day / "order_items.csv", index=False)

    shr = run_etl_with_f1_repair("2026-05-02", raw_base=raw, db_file=db)
    assert shr.escalated
    assert not shr.repaired
    assert shr.second is None


def test_dry_run_does_not_modify_orders_csv(tmp_path: Path) -> None:
    raw = tmp_path / "raw"
    db = tmp_path / "pipeline.db"
    gr = tmp_path / "guardrails.yaml"
    gr.write_text(
        yaml.safe_dump(
            {
                "llm": {"model": "x", "max_steps": 8, "max_tokens": 4096},
                "automation": {
                    "min_confidence_auto_fix": 0.82,
                    "allow_tools": ["remap_column", "rerun_etl_date"],
                    "dry_run": True,
                },
                "paths": {"sqlite_path": "data/warehouse/pipeline.db", "raw_root": "data/raw"},
            },
        ),
        encoding="utf-8",
    )
    date = "2026-05-03"
    day_dir = generate_for_date(date, out_root=raw, seed=4, n_orders=4, n_products=2)
    inject_f1_schema_rename(day_dir)

    shr = run_etl_with_f1_repair(
        date,
        raw_base=raw,
        db_file=db,
        guardrails_file=gr,
    )
    assert shr.dry_run
    assert not shr.repaired
    df = pd.read_csv(day_dir / "orders.csv")
    assert "amount_total" in df.columns
    assert "total_amount" not in df.columns


def test_f3_dedupe_self_heal(tmp_path: Path) -> None:
    raw = tmp_path / "raw"
    db = tmp_path / "pipeline.db"
    date = "2026-05-10"
    day_dir = generate_for_date(date, out_root=raw, seed=11, n_orders=7, n_products=3)
    inject_f3_duplicate_order_rows(day_dir, n_extra_copies=1)

    shr = run_etl_with_auto_repair(date, raw_base=raw, db_file=db)
    assert shr.repaired
    assert shr.second is not None
    assert shr.second.ok
    assert shr.second.rows_loaded["orders"] == 7


def test_f2_quarantine_self_heal(tmp_path: Path) -> None:
    raw = tmp_path / "raw"
    db = tmp_path / "pipeline.db"
    date = "2026-05-11"
    day_dir = generate_for_date(date, out_root=raw, seed=12, n_orders=10, n_products=3)
    inject_f2_null_customer_spike(day_dir, ratio=0.4, seed=0)

    shr = run_etl_with_auto_repair(date, raw_base=raw, db_file=db)
    assert shr.repaired
    assert shr.second is not None
    assert shr.second.ok
    assert shr.second.rows_loaded["orders"] < 10


def test_f4_missing_folder_escalates(tmp_path: Path) -> None:
    raw = tmp_path / "raw"
    db = tmp_path / "pipeline.db"
    date = "2026-05-12"
    generate_for_date(date, out_root=raw, seed=1, n_orders=3, n_products=2)
    inject_f4_remove_date_folder(raw, date)

    shr = run_etl_with_auto_repair(date, raw_base=raw, db_file=db)
    assert shr.escalated
    assert shr.second is None
    assert not shr.repaired
    assert "F4" in shr.message or "missing" in shr.message.lower()
