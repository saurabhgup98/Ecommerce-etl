"""Tool: quarantine orders with null/empty customer_id; strip matching order_items."""

from __future__ import annotations

from pathlib import Path

import pandas as pd

from agentic_etl.storage.db import connect, init_schema, insert_quarantine_order_row


def _bad_customer_mask(series: pd.Series) -> pd.Series:
    def _is_bad(v: object) -> bool:
        if pd.isna(v):
            return True
        return str(v).strip() == ""

    return series.map(_is_bad)


def quarantine_null_customer_orders(
    day_dir: Path,
    load_date: str,
    db_path: Path,
    *,
    reason: str = "null_or_empty_customer_id",
) -> tuple[int, int]:
    """
    Move rows with null/empty ``customer_id`` from ``orders.csv`` into ``quarantine_orders``,
    remove matching rows from ``order_items.csv``, rewrite CSVs.

    Returns (quarantined_order_rows, removed_order_item_rows).
    """
    orders_path = day_dir / "orders.csv"
    items_path = day_dir / "order_items.csv"
    orders = pd.read_csv(orders_path)
    items = pd.read_csv(items_path)

    bad = _bad_customer_mask(orders["customer_id"])
    if not bad.any():
        return 0, 0

    bad_orders = orders.loc[bad]
    bad_ids = set(bad_orders["order_id"].astype(str))

    conn = connect(db_path)
    try:
        init_schema(conn)
        for _, row in bad_orders.iterrows():
            ts = row.get("order_ts")
            ts_str = "" if pd.isna(ts) else str(ts)
            cid = row.get("customer_id")
            cid_str = None if pd.isna(cid) else str(cid)
            insert_quarantine_order_row(
                conn,
                load_date,
                reason,
                order_id=str(row["order_id"]),
                customer_id=cid_str,
                order_ts=ts_str or None,
                status=str(row["status"]) if not pd.isna(row.get("status")) else None,
                total_amount=(
                    float(row["total_amount"])
                    if not pd.isna(row.get("total_amount"))
                    else None
                ),
                currency=str(row["currency"]) if not pd.isna(row.get("currency")) else None,
            )
        conn.commit()
    finally:
        conn.close()

    orders_kept = orders.loc[~bad].reset_index(drop=True)
    items_kept = items.loc[~items["order_id"].astype(str).isin(bad_ids)].reset_index(drop=True)

    orders_kept.to_csv(orders_path, index=False)
    items_kept.to_csv(items_path, index=False)

    return int(bad.sum()), int(len(items) - len(items_kept))
