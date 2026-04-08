"""Failure injection helpers for reproducible anomaly scenarios."""

from __future__ import annotations

import random
import shutil
from pathlib import Path

import pandas as pd


def inject_f1_schema_rename(day_dir: Path) -> Path:
    """
    F1: simulate upstream schema drift by renaming `total_amount` -> `amount_total`
    in orders.csv for a given date folder.
    """
    orders_path = day_dir / "orders.csv"
    if not orders_path.is_file():
        raise FileNotFoundError(f"Missing orders.csv at {orders_path}")

    df = pd.read_csv(orders_path)
    if "total_amount" not in df.columns:
        raise ValueError("Cannot inject F1: `total_amount` column not found in orders.csv")
    if "amount_total" in df.columns:
        raise ValueError("Cannot inject F1: `amount_total` already exists in orders.csv")

    df = df.rename(columns={"total_amount": "amount_total"})
    df.to_csv(orders_path, index=False)
    return orders_path


def inject_f2_null_customer_spike(
    day_dir: Path,
    *,
    ratio: float = 0.35,
    seed: int = 1,
) -> Path:
    """
    F2: set ``customer_id`` to null/empty for a fraction of orders (not-null / quality failure).
    """
    orders_path = day_dir / "orders.csv"
    if not orders_path.is_file():
        raise FileNotFoundError(f"Missing orders.csv at {orders_path}")
    df = pd.read_csv(orders_path)
    if "customer_id" not in df.columns:
        raise ValueError("Cannot inject F2: `customer_id` column missing")
    rng = random.Random(seed)
    n = max(1, int(len(df) * ratio))
    idx = rng.sample(range(len(df)), min(n, len(df)))
    for i in idx:
        df.loc[i, "customer_id"] = pd.NA
    df.to_csv(orders_path, index=False)
    return orders_path


def inject_f3_duplicate_order_rows(day_dir: Path, *, n_extra_copies: int = 1) -> Path:
    """
    F3: append duplicate full order rows (same ``order_id``) to trigger uniqueness failure.
    """
    orders_path = day_dir / "orders.csv"
    if not orders_path.is_file():
        raise FileNotFoundError(f"Missing orders.csv at {orders_path}")
    df = pd.read_csv(orders_path)
    if df.empty:
        raise ValueError("Cannot inject F3: orders.csv is empty")
    extra = pd.concat([df.iloc[[0]]] * n_extra_copies, ignore_index=True)
    out = pd.concat([df, extra], ignore_index=True)
    out.to_csv(orders_path, index=False)
    return orders_path


def inject_f4_remove_date_folder(raw_root: Path, date: str) -> None:
    """
    F4: delete ``raw_root / date`` so the daily batch is missing (escalate-only in real life).
    """
    day_dir = raw_root / date
    if day_dir.is_dir():
        shutil.rmtree(day_dir)
