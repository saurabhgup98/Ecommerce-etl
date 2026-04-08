"""Load validated raw CSVs into SQLite for one load date."""

from __future__ import annotations

import json
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

import pandas as pd

from agentic_etl.config import raw_root, sqlite_path
from agentic_etl.quality.validate import (
    ValidationReport,
    validate_order_items,
    validate_orders,
    validate_products,
)
from agentic_etl.storage.db import (
    connect,
    delete_orders_for_load_date,
    init_schema,
    insert_incident,
)


@dataclass
class EtlResult:
    load_date: str
    reports: list[ValidationReport]
    rows_loaded: dict[str, int]

    @property
    def ok(self) -> bool:
        return all(r.ok for r in self.reports)


def _read_raw(day_dir: Path) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    products = pd.read_csv(day_dir / "products.csv")
    orders = pd.read_csv(day_dir / "orders.csv", parse_dates=["order_ts"])
    order_items = pd.read_csv(day_dir / "order_items.csv")
    return products, orders, order_items


def run_etl(
    load_date: str,
    *,
    raw_base: Path | None = None,
    db_file: Path | None = None,
    on_validation_failure: Callable[[str, list[ValidationReport]], None] | None = None,
) -> EtlResult:
    """
    Validate raw folder ``raw_base / load_date`` and merge into the warehouse.
    ``load_date`` is the business date string (YYYY-MM-DD) used for idempotent reload.
    """
    base = raw_base or raw_root()
    day_dir = base / load_date
    if not day_dir.is_dir():
        raise FileNotFoundError(f"Missing raw folder: {day_dir}")
    db = db_file or sqlite_path()

    products, orders, order_items = _read_raw(day_dir)
    r_prod = validate_products(products)
    r_ord = validate_orders(orders)
    r_items = validate_order_items(order_items)
    reports = [r_prod, r_ord, r_items]

    if not all(r.ok for r in reports):
        conn = connect(db)
        try:
            init_schema(conn)
            for rep in reports:
                if rep.ok:
                    continue
                insert_incident(
                    conn=conn,
                    load_date=load_date,
                    dataset=rep.dataset,
                    error_count=len(rep.errors),
                    details_json=json.dumps(rep.errors, default=str),
                )
        finally:
            conn.close()
        # Step 3: hook for incident creation (will wire real DB incident logger in next step)
        if on_validation_failure is not None:
            on_validation_failure(load_date, reports)
        return EtlResult(load_date=load_date, reports=reports, rows_loaded={})

    conn = connect(db)
    try:
        init_schema(conn)

        cur = conn.cursor()
        for row in products.itertuples(index=False):
            cur.execute(
                """
                INSERT OR REPLACE INTO products (product_id, name, category, list_price)
                VALUES (?, ?, ?, ?)
                """,
                (row.product_id, row.name, row.category, float(row.list_price)),
            )

        delete_orders_for_load_date(conn, load_date)

        orders_out = orders.copy()
        orders_out["order_ts"] = orders_out["order_ts"].dt.strftime("%Y-%m-%dT%H:%M:%S")
        orders_out["loaded_on"] = load_date
        orders_out.to_sql("orders", conn, if_exists="append", index=False)
        order_items.to_sql("order_items", conn, if_exists="append", index=False)

        conn.commit()
    finally:
        conn.close()

    return EtlResult(
        load_date=load_date,
        reports=reports,
        rows_loaded={
            "products": len(products),
            "orders": len(orders),
            "order_items": len(order_items),
        },
    )