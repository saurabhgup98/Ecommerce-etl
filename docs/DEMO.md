# Demo script (P0)

Run from the package root `hiring-projects/agentic-etl-ecommerce` (so `config/guardrails.yaml` resolves).

## One command

```bash
pip install -e ".[dev]"
make demo
```

Equivalent without Make:

```bash
python -m agentic_etl.demo_harness
```

Optional date argument:

```bash
python -m agentic_etl.demo_harness 2026-05-15
```

## What it does

1. Writes `data/raw/<date>/{products,orders,order_items}.csv`.
2. Injects **F1** (renames `total_amount` → `amount_total` in `orders.csv`).
3. Runs `run_etl_with_auto_repair` (remap + second ETL when guardrails allow).

## LangGraph + optional LLM

Rule-based repair (default, no API cost):

```bash
etl-demo run-etl-repair-graph 2026-04-01
```

With LLM structured plan (audited to `audit_events`; requires `OPENAI_API_KEY`):

```bash
etl-demo run-etl-repair-graph 2026-04-01 --llm
```

Strict mode (escalate if the model disagrees with rule-based failure class):

```bash
etl-demo run-etl-repair-graph 2026-04-01 --llm --llm-strict
```

## Metrics (§14)

After scripted runs, append a CSV row:

```python
from pathlib import Path
from agentic_etl.benchmarks.record_metrics import timed_self_heal_scenario
from agentic_etl.agent.self_heal import run_etl_with_auto_repair

timed_self_heal_scenario(
    "F1",
    lambda: run_etl_with_auto_repair("2026-04-01"),
    results_path=Path("benchmarks/results.csv"),
)
```

Gitignored file: `benchmarks/results.csv` (created on first write).
