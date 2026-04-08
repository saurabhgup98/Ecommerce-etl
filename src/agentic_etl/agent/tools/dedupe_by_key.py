"""Tool: dedupe orders by order_id (and trim duplicate order_items rows)."""

from __future__ import annotations

from pathlib import Path

import pandas as pd


def dedupe_orders_csv(day_dir: Path, *, keep: str = "first") -> tuple[int, int]:
    """
    Drop duplicate ``order_id`` in ``orders.csv`` (keep first/last).
    Drop duplicate (``order_id``, ``product_id``) rows in ``order_items.csv``.

    Returns (orders_rows_removed, order_items_rows_removed).
    """
    orders_path = day_dir / "orders.csv"
    items_path = day_dir / "order_items.csv"
    orders = pd.read_csv(orders_path)
    items = pd.read_csv(items_path)

    before_o = len(orders)
    orders_deduped = orders.drop_duplicates(subset=["order_id"], keep=keep).reset_index(drop=True)
    removed_o = before_o - len(orders_deduped)

    before_i = len(items)
    items_deduped = items.drop_duplicates(subset=["order_id", "product_id"], keep=keep).reset_index(
        drop=True
    )
    removed_i = before_i - len(items_deduped)

    orders_deduped.to_csv(orders_path, index=False)
    items_deduped.to_csv(items_path, index=False)

    return removed_o, removed_i
