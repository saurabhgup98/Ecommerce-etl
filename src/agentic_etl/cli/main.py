"""CLI — ETL and demo commands."""

from __future__ import annotations

from pathlib import Path

import typer

from agentic_etl.quality.validate import ValidationReport

app = typer.Typer(no_args_is_help=True, help="Agentic ETL e-commerce demo CLI")

@app.command()
def version() -> None:
    """Print package version."""
    from agentic_etl import __version__

    typer.echo(__version__)

@app.command("generate-data")
def generate_data(
    date: str = typer.Argument(..., help="Business date folder YYYY-MM-DD"),
    seed: int = typer.Option(42, help="RNG seed for reproducible CSVs"),
    orders: int = typer.Option(25, help="Number of orders"),
    products: int = typer.Option(12, help="Number of products"),
) -> None:
    """Write synthetic products.csv, orders.csv, order_items.csv under data/raw/<date>/."""
    from agentic_etl.pipelines.generate import generate_for_date

    out = generate_for_date(date, seed=seed, n_orders=orders, n_products=products)
    typer.echo(f"Wrote raw data to {out.resolve()}")


@app.command("run-etl")
def run_etl_cmd(
    date: str = typer.Argument(..., help="Load date YYYY-MM-DD (raw subfolder name)"),
    raw_root: Path | None = typer.Option(
        None,
        "--raw-root",
        help="Override raw root (default: paths.raw_root from config/guardrails.yaml)",
    ),
    db: Path | None = typer.Option(
        None,
        "--db",
        help="Override SQLite path (default: paths.sqlite_path from config)",
    ),
) -> None:
    """Validate raw CSVs with Pandera and load into SQLite."""
    from agentic_etl.pipelines.etl import run_etl

    result = run_etl(date, raw_base=raw_root, db_file=db)
    for rep in result.reports:
        status = "OK" if rep.ok else "FAIL"
        typer.echo(f"  [{status}] {rep.dataset}")
        if not rep.ok:
            for err in rep.errors:
                typer.echo(f"    - {err.get('message', err)}")
    if result.ok:
        typer.echo(f"Loaded: {result.rows_loaded}")
    else:
        raise typer.Exit(code=1)


@app.command("inject-f1")
def inject_f1(
    date: str = typer.Argument(..., help="Business date folder YYYY-MM-DD"),
    raw_root: Path | None = typer.Option(
        None,
        "--raw-root",
        help="Override raw root (default: paths.raw_root from config/guardrails.yaml)",
    ),
) -> None:
    """Inject F1 schema mismatch by renaming orders.total_amount -> amount_total."""
    from agentic_etl.config import raw_root as cfg_raw_root
    from agentic_etl.pipelines.failures import inject_f1_schema_rename

    base = raw_root or cfg_raw_root()
    day_dir = base / date
    out = inject_f1_schema_rename(day_dir)
    typer.echo(f"Injected F1 in {out.resolve()}")


@app.command("inject-f2")
def inject_f2(
    date: str = typer.Argument(..., help="Business date folder YYYY-MM-DD"),
    raw_root: Path | None = typer.Option(
        None,
        "--raw-root",
        help="Override raw root (default: paths.raw_root from config/guardrails.yaml)",
    ),
    ratio: float = typer.Option(0.35, help="Fraction of orders to null out customer_id"),
    seed: int = typer.Option(1, help="RNG seed"),
) -> None:
    """Inject F2: null/empty customer_id spike in orders.csv."""
    from agentic_etl.config import raw_root as cfg_raw_root
    from agentic_etl.pipelines.failures import inject_f2_null_customer_spike

    base = raw_root or cfg_raw_root()
    day_dir = base / date
    out = inject_f2_null_customer_spike(day_dir, ratio=ratio, seed=seed)
    typer.echo(f"Injected F2 in {out.resolve()}")


@app.command("inject-f3")
def inject_f3(
    date: str = typer.Argument(..., help="Business date folder YYYY-MM-DD"),
    raw_root: Path | None = typer.Option(
        None,
        "--raw-root",
        help="Override raw root (default: paths.raw_root from config/guardrails.yaml)",
    ),
    copies: int = typer.Option(1, help="How many duplicate copies of first order row to append"),
) -> None:
    """Inject F3: duplicate order_id rows in orders.csv."""
    from agentic_etl.config import raw_root as cfg_raw_root
    from agentic_etl.pipelines.failures import inject_f3_duplicate_order_rows

    base = raw_root or cfg_raw_root()
    day_dir = base / date
    out = inject_f3_duplicate_order_rows(day_dir, n_extra_copies=copies)
    typer.echo(f"Injected F3 in {out.resolve()}")


@app.command("inject-f4")
def inject_f4(
    date: str = typer.Argument(..., help="Business date folder YYYY-MM-DD to remove"),
    raw_root: Path | None = typer.Option(
        None,
        "--raw-root",
        help="Override raw root (default: paths.raw_root from config/guardrails.yaml)",
    ),
    yes: bool = typer.Option(
        False,
        "--yes",
        help="Required: confirm deletion of the date folder",
    ),
) -> None:
    """Inject F4: delete the entire raw date folder (missing batch)."""
    if not yes:
        typer.echo("Refusing to delete folder without --yes")
        raise typer.Exit(code=1)
    from agentic_etl.config import raw_root as cfg_raw_root
    from agentic_etl.pipelines.failures import inject_f4_remove_date_folder

    base = raw_root or cfg_raw_root()
    inject_f4_remove_date_folder(base, date)
    typer.echo(f"Removed raw folder {base / date}")


@app.command("run-etl-repair")
def run_etl_repair_cmd(
    date: str = typer.Argument(..., help="Load date YYYY-MM-DD (raw subfolder name)"),
    raw_root: Path | None = typer.Option(
        None,
        "--raw-root",
        help="Override raw root (default: paths.raw_root from config/guardrails.yaml)",
    ),
    db: Path | None = typer.Option(
        None,
        "--db",
        help="Override SQLite path (default: paths.sqlite_path from config)",
    ),
    guardrails: Path | None = typer.Option(
        None,
        "--guardrails",
        help="Override path to guardrails.yaml",
    ),
) -> None:
    """
    Run ETL; on failure try rule-based repairs (F1 remap, F3 dedupe, F2 quarantine)
    per config/guardrails.yaml. Missing raw folder (F4) escalates only.
    """
    from agentic_etl.agent.self_heal import run_etl_with_auto_repair

    res = run_etl_with_auto_repair(
        date,
        raw_base=raw_root,
        db_file=db,
        guardrails_file=guardrails,
    )

    def _print_result(label: str, reports: list[ValidationReport]) -> None:
        typer.echo(label)
        for rep in reports:
            status = "OK" if rep.ok else "FAIL"
            typer.echo(f"  [{status}] {rep.dataset}")
            if not rep.ok:
                for err in rep.errors:
                    typer.echo(f"    - {err.get('message', err)}")

    _print_result("First run:", res.first.reports)
    if res.second is not None:
        _print_result("Second run:", res.second.reports)

    typer.echo(res.message)
    if res.second is not None and res.second.ok:
        typer.echo(f"Loaded: {res.second.rows_loaded}")
    elif res.first.ok:
        typer.echo(f"Loaded: {res.first.rows_loaded}")

    success = res.first.ok or (res.second is not None and res.second.ok)
    if res.dry_run:
        raise typer.Exit(0)
    if not success:
        raise typer.Exit(code=1)


@app.command("run-etl-repair-graph")
def run_etl_repair_graph_cmd(
    date: str = typer.Argument(..., help="Load date YYYY-MM-DD (raw subfolder name)"),
    raw_root: Path | None = typer.Option(
        None,
        "--raw-root",
        help="Override raw root (default: paths.raw_root from config/guardrails.yaml)",
    ),
    db: Path | None = typer.Option(
        None,
        "--db",
        help="Override SQLite path (default: paths.sqlite_path from config)",
    ),
    guardrails: Path | None = typer.Option(
        None,
        "--guardrails",
        help="Override path to guardrails.yaml",
    ),
    llm: bool = typer.Option(
        False,
        "--llm",
        help=(
            "Call OpenAI for a structured plan (audited); rule repair runs unless "
            "--llm-strict blocks on disagreement"
        ),
    ),
    llm_strict: bool = typer.Option(
        False,
        "--llm-strict",
        help="If --llm: escalate when the model disagrees with rule-based failure class",
    ),
) -> None:
    """LangGraph repair path (observe → optional LLM plan → repair → persist)."""
    from agentic_etl.agent.graph_repair import run_etl_with_graph_repair

    res = run_etl_with_graph_repair(
        date,
        raw_base=raw_root,
        db_file=db,
        guardrails_file=guardrails,
        use_llm=llm,
        llm_strict=llm_strict,
    )

    def _print_result(label: str, reports: list[ValidationReport]) -> None:
        typer.echo(label)
        for rep in reports:
            status = "OK" if rep.ok else "FAIL"
            typer.echo(f"  [{status}] {rep.dataset}")
            if not rep.ok:
                for err in rep.errors:
                    typer.echo(f"    - {err.get('message', err)}")

    _print_result("First run:", res.first.reports)
    if res.second is not None:
        _print_result("Second run:", res.second.reports)

    typer.echo(res.message)
    if res.second is not None and res.second.ok:
        typer.echo(f"Loaded: {res.second.rows_loaded}")
    elif res.first.ok:
        typer.echo(f"Loaded: {res.first.rows_loaded}")

    success = res.first.ok or (res.second is not None and res.second.ok)
    if res.dry_run:
        raise typer.Exit(0)
    if not success:
        raise typer.Exit(code=1)


@app.command("demo")
def demo_cmd(
    date: str = typer.Argument(
        "2026-04-30",
        help="Business date folder YYYY-MM-DD",
    ),
) -> None:
    """Generate data, inject F1, run auto-repair (see docs/DEMO.md)."""
    from agentic_etl.demo_harness import run_demo

    raise typer.Exit(run_demo(date))


if __name__ == "__main__":
    app()