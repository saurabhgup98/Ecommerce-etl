"""SQLite warehouse: DDL and helpers."""

from __future__ import annotations

import sqlite3
from pathlib import Path

DDL = """
CREATE TABLE IF NOT EXISTS products (
  product_id TEXT PRIMARY KEY,
  name TEXT NOT NULL,
  category TEXT NOT NULL,
  list_price REAL NOT NULL
);

CREATE TABLE IF NOT EXISTS orders (
  order_id TEXT PRIMARY KEY,
  customer_id TEXT NOT NULL,
  order_ts TEXT NOT NULL,
  status TEXT NOT NULL,
  total_amount REAL NOT NULL,
  currency TEXT NOT NULL,
  loaded_on TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS order_items (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  order_id TEXT NOT NULL,
  product_id TEXT NOT NULL,
  qty INTEGER NOT NULL,
  unit_price REAL NOT NULL,
  FOREIGN KEY (order_id) REFERENCES orders(order_id)
);

CREATE TABLE IF NOT EXISTS incidents (
  incident_id INTEGER PRIMARY KEY AUTOINCREMENT,
  created_at TEXT NOT NULL,
  load_date TEXT NOT NULL,
  dataset TEXT NOT NULL,
  error_count INTEGER NOT NULL,
  status TEXT NOT NULL,
  details_json TEXT
);

CREATE TABLE IF NOT EXISTS quarantine_orders (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  load_date TEXT NOT NULL,
  quarantined_at TEXT NOT NULL,
  reason TEXT NOT NULL,
  order_id TEXT,
  customer_id TEXT,
  order_ts TEXT,
  status TEXT,
  total_amount REAL,
  currency TEXT
);

CREATE TABLE IF NOT EXISTS audit_events (
  event_id INTEGER PRIMARY KEY AUTOINCREMENT,
  run_id TEXT,
  incident_id INTEGER,
  ts TEXT NOT NULL,
  actor TEXT NOT NULL,
  message TEXT NOT NULL,
  payload_json TEXT
);
"""


def _existing_columns(conn: sqlite3.Connection, table: str) -> set[str]:
    cur = conn.execute(f"PRAGMA table_info({table})")
    return {row[1] for row in cur.fetchall()}


def migrate_schema(conn: sqlite3.Connection) -> None:
    """Add §12 columns to ``incidents`` on existing DBs; ``audit_events`` is in base DDL."""
    cols = _existing_columns(conn, "incidents")
    for name, sql_type in (
        ("run_id", "TEXT"),
        ("failure_signature", "TEXT"),
        ("hypothesis", "TEXT"),
        ("confidence", "REAL"),
        ("chosen_tool", "TEXT"),
        ("tool_args_json", "TEXT"),
        ("resolved_at", "TEXT"),
        ("notes", "TEXT"),
    ):
        if name not in cols:
            conn.execute(f"ALTER TABLE incidents ADD COLUMN {name} {sql_type}")
    conn.commit()


def connect(db_path: Path) -> sqlite3.Connection:
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(db_path)
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init_schema(conn: sqlite3.Connection) -> None:
    conn.executescript(DDL)
    conn.commit()
    migrate_schema(conn)


_INCIDENT_PATCHABLE = frozenset(
    {
        "status",
        "run_id",
        "failure_signature",
        "hypothesis",
        "confidence",
        "chosen_tool",
        "tool_args_json",
        "resolved_at",
        "notes",
    },
)


def insert_audit_event(
    conn: sqlite3.Connection,
    *,
    run_id: str | None,
    actor: str,
    message: str,
    payload_json: str | None = None,
    incident_id: int | None = None,
) -> None:
    conn.execute(
        """
        INSERT INTO audit_events (run_id, incident_id, ts, actor, message, payload_json)
        VALUES (?, ?, datetime('now'), ?, ?, ?)
        """,
        (run_id, incident_id, actor, message, payload_json),
    )
    conn.commit()


def patch_open_incidents(
    conn: sqlite3.Connection,
    load_date: str,
    **updates: object,
) -> int:
    """
    Update rows with ``status = 'open'`` for ``load_date``.
    Returns number of rows matched (``cursor.rowcount`` may be -1 on some SQLite builds).
    """
    sets: list[str] = []
    vals: list[object] = []
    for key, val in updates.items():
        if val is None or key not in _INCIDENT_PATCHABLE:
            continue
        sets.append(f"{key} = ?")
        vals.append(val)
    if not sets:
        return 0
    vals.append(load_date)
    sql = f"UPDATE incidents SET {', '.join(sets)} WHERE load_date = ? AND status = 'open'"
    cur = conn.execute(sql, vals)
    conn.commit()
    return int(cur.rowcount) if cur.rowcount is not None else 0


def delete_orders_for_load_date(conn: sqlite3.Connection, load_date: str) -> None:
    """Remove orders (and items) previously loaded for this business date."""
    conn.execute(
        """
        DELETE FROM order_items
        WHERE order_id IN (SELECT order_id FROM orders WHERE loaded_on = ?)
        """,
        (load_date,),
    )
    conn.execute("DELETE FROM orders WHERE loaded_on = ?", (load_date,))
    conn.commit()


def insert_incident(
    conn: sqlite3.Connection,
    load_date: str,
    dataset: str,
    error_count: int,
    details_json: str,
) -> None:
    conn.execute(
        """
        INSERT INTO incidents (created_at, load_date, dataset, error_count, status, details_json)
        VALUES (datetime('now'), ?, ?, ?, 'open', ?)
        """,
        (load_date, dataset, error_count, details_json),
    )
    conn.commit()


def insert_quarantine_order_row(
    conn: sqlite3.Connection,
    load_date: str,
    reason: str,
    *,
    order_id: str | None,
    customer_id: str | None,
    order_ts: str | None,
    status: str | None,
    total_amount: float | None,
    currency: str | None,
) -> None:
    conn.execute(
        """
        INSERT INTO quarantine_orders (
          load_date, quarantined_at, reason,
          order_id, customer_id, order_ts, status, total_amount, currency
        )
        VALUES (?, datetime('now'), ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            load_date,
            reason,
            order_id,
            customer_id,
            order_ts,
            status,
            total_amount,
            currency,
        ),
    )
