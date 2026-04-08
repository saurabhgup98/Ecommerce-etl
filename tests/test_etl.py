from __future__ import annotations

import sqlite3
from pathlib import Path

import pandas as pd

from agentic_etl.pipelines.etl import run_etl
from agentic_etl.pipelines.failures import inject_f1_schema_rename
from agentic_etl.pipelines.generate import generate_for_date


def test_generate_and_etl_roundtrip(tmp_path: Path) -> None:
    raw = tmp_path / "raw"
    db = tmp_path / "pipeline.db"
    generate_for_date("2026-04-01", out_root=raw, seed=7, n_orders=8, n_products=5)
    result = run_etl("2026-04-01", raw_base=raw, db_file=db)
    assert result.ok
    assert result.rows_loaded["orders"] == 8
    assert result.rows_loaded["products"] == 5


def test_etl_fails_on_invalid_status(tmp_path: Path) -> None:
    raw = tmp_path / "raw"
    db = tmp_path / "pipeline.db"
    day = raw / "2026-04-02"
    day.mkdir(parents=True)
    pd.DataFrame(
        [
            {
                "product_id": "P0001",
                "name": "X",
                "category": "electronics",
                "list_price": 10.0,
            }
        ]
    ).to_csv(day / "products.csv", index=False)
    pd.DataFrame(
        [
            {
                "order_id": "O-1",
                "customer_id": "C1",
                "order_ts": "2026-04-02T12:00:00",
                "status": "invalid_status",
                "total_amount": 10.0,
                "currency": "INR",
            }
        ]
    ).to_csv(day / "orders.csv", index=False)
    pd.DataFrame(
        [{"order_id": "O-1", "product_id": "P0001", "qty": 1, "unit_price": 10.0}]
    ).to_csv(day / "order_items.csv", index=False)

    result = run_etl("2026-04-02", raw_base=raw, db_file=db)
    assert not result.ok
    orders_rep = next(r for r in result.reports if r.dataset == "orders")
    assert not orders_rep.ok
    assert orders_rep.errors


def test_f1_schema_rename_causes_orders_validation_failure(tmp_path: Path) -> None:
    raw = tmp_path / "raw"
    db = tmp_path / "pipeline.db"
    date = "2026-04-03"
    day_dir = generate_for_date(date, out_root=raw, seed=9, n_orders=6, n_products=4)

    inject_f1_schema_rename(day_dir)
    result = run_etl(date, raw_base=raw, db_file=db)

    assert not result.ok
    orders_rep = next(r for r in result.reports if r.dataset == "orders")
    assert not orders_rep.ok
    assert orders_rep.errors


def test_failed_etl_writes_incident_rows(tmp_path: Path) -> None:
    raw = tmp_path / "raw"
    db = tmp_path / "pipeline.db"
    date = "2026-04-04"
    day_dir = generate_for_date(date, out_root=raw, seed=13, n_orders=6, n_products=4)

    inject_f1_schema_rename(day_dir)
    result = run_etl(date, raw_base=raw, db_file=db)
    assert not result.ok

    conn = sqlite3.connect(db)
    try:
        rows = conn.execute(
            "SELECT dataset, error_count, status FROM incidents WHERE load_date = ?",
            (date,),
        ).fetchall()
    finally:
        conn.close()

    assert rows
    assert any(r[0] == "orders" for r in rows)