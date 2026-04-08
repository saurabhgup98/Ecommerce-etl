"""Synthetic e-commerce CSVs for a given business date."""

from __future__ import annotations

import random
from datetime import datetime
from pathlib import Path

import pandas as pd

from agentic_etl.config import raw_root

CATEGORIES = ("electronics", "apparel", "home", "books")
STATUSES = ("pending", "paid", "shipped", "cancelled")


def _iso_day(d: str) -> datetime:
    return datetime.fromisoformat(d)


def generate_for_date(
    business_date: str,
    *,
    seed: int = 42,
    n_orders: int = 25,
    n_products: int = 12,
    out_root: Path | None = None,
) -> Path:
    """
    Write products.csv, orders.csv, order_items.csv under ``raw_root / business_date``.
    All order_ts values fall on business_date (UTC midnight + hour offset).
    """
    rng = random.Random(seed)
    root = out_root or raw_root()
    day_dir = root / business_date
    day_dir.mkdir(parents=True, exist_ok=True)

    products = []
    for i in range(n_products):
        pid = f"P{i+1:04d}"
        products.append(
            {
                "product_id": pid,
                "name": f"Product {pid}",
                "category": rng.choice(CATEGORIES),
                "list_price": round(rng.uniform(99, 9999), 2),
            }
        )
    pd.DataFrame(products).to_csv(day_dir / "products.csv", index=False)

    base = _iso_day(business_date)
    orders_rows = []
    items_rows = []
    for j in range(n_orders):
        oid = f"O-{business_date}-{j+1:04d}"
        cid = f"C{rng.randint(1, 200):05d}"
        status = rng.choice(STATUSES)
        currency = rng.choice(["INR", "USD"])
        n_lines = rng.randint(1, 4)
        lines = []
        subtotal = 0.0
        for _ in range(n_lines):
            p = rng.choice(products)
            qty = rng.randint(1, 3)
            unit = round(p["list_price"] * rng.uniform(0.85, 1.0), 2)
            subtotal += qty * unit
            lines.append(
                {
                    "order_id": oid,
                    "product_id": p["product_id"],
                    "qty": qty,
                    "unit_price": unit,
                }
            )
        total = round(subtotal, 2)
        hour = rng.randint(9, 22)
        minute = rng.randint(0, 59)
        ts = base.replace(hour=hour, minute=minute)
        orders_rows.append(
            {
                "order_id": oid,
                "customer_id": cid,
                "order_ts": ts.isoformat(timespec="seconds"),
                "status": status,
                "total_amount": total,
                "currency": currency,
            }
        )
        items_rows.extend(lines)

    pd.DataFrame(orders_rows).to_csv(day_dir / "orders.csv", index=False)
    pd.DataFrame(items_rows).to_csv(day_dir / "order_items.csv", index=False)
    return day_dir
