"""One-shot demo: synthetic day → inject F1 → self-heal → success message."""

from __future__ import annotations

import sys
from pathlib import Path


def run_demo(
    date: str = "2026-04-30",
    *,
    seed: int = 42,
    n_orders: int = 20,
    n_products: int = 8,
) -> int:
    """Return process exit code (0 = repaired and loaded)."""
    from agentic_etl.agent.self_heal import run_etl_with_auto_repair
    from agentic_etl.pipelines.failures import inject_f1_schema_rename
    from agentic_etl.pipelines.generate import generate_for_date

    raw = Path("data/raw")
    print(f"Generating {date} under {raw.resolve()} ...")
    generate_for_date(date, out_root=raw, seed=seed, n_orders=n_orders, n_products=n_products)
    print("Injecting F1 (rename total_amount → amount_total) ...")
    inject_f1_schema_rename(raw / date)
    print("Running ETL with auto-repair ...")
    res = run_etl_with_auto_repair(date)
    print(res.message)
    if res.second and res.second.ok:
        print(f"Loaded: {res.second.rows_loaded}")
        return 0
    if res.first.ok:
        print(f"Loaded: {res.first.rows_loaded}")
        return 0
    return 1


def main() -> None:
    date = sys.argv[1] if len(sys.argv) > 1 else "2026-04-30"
    raise SystemExit(run_demo(date))


if __name__ == "__main__":
    main()
