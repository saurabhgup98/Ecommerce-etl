# Agentic Self-Healing E-Commerce ETL

Daily batch ETL with Pandera validation, SQLite warehouse, injectable failure modes (F1–F4), rule-based self-heal, and an optional **LangGraph** path with **OpenAI** structured planning (audited).

## Canonical specification

[`../AGENTIC_ETL_ECOMMERCE_ARCHITECTURE.md`](../AGENTIC_ETL_ECOMMERCE_ARCHITECTURE.md)

## Quick start

```bash
cd hiring-projects/agentic-etl-ecommerce
python -m venv .venv
# Windows: .venv\Scripts\activate
pip install -e ".[dev]"

etl-demo generate-data 2026-04-01
etl-demo run-etl 2026-04-01
```

## One-command demo (P0)

From this directory:

```bash
make demo
# or
etl-demo demo
# or
python -m agentic_etl.demo_harness
```

See [`docs/DEMO.md`](docs/DEMO.md) for LangGraph/LLM flags and metrics.

## CLI highlights

| Command | Purpose |
|--------|---------|
| `etl-demo generate-data <date>` | Synthetic CSVs under `data/raw/<date>/` |
| `etl-demo run-etl <date>` | Validate + load SQLite |
| `etl-demo inject-f1` … `inject-f4` | Failure injection (F4 needs `--yes`) |
| `etl-demo run-etl-repair <date>` | Rule-based self-heal (reads `config/guardrails.yaml`) |
| `etl-demo run-etl-repair-graph <date>` | LangGraph repair; `--llm` / `--llm-strict` optional |
| `etl-demo demo` | Generate → inject F1 → auto-repair |

## Configuration

- **Guardrails:** `config/guardrails.yaml` (`automation`, `llm`, `paths`).
- **Optional LLM:** copy `.env.example` → `.env` and set `OPENAI_API_KEY` for `run-etl-repair-graph --llm`.

## Docker (optional)

From `docker/`:

```bash
docker compose -f docker/docker-compose.yml build
docker compose -f docker/docker-compose.yml run --rm etl-demo etl-demo demo
```

(Build context is the project root; adjust paths if you invoke compose from the repo root.)

## Examples

- [`examples/incident_example.json`](examples/incident_example.json) — sample validation failure shape.

## Automated checks

```bash
pytest -q
ruff check src tests
```

## Stack notes

- **Data quality:** [Pandera](https://pandera.readthedocs.io/) (`pandera.pandas` schemas in `src/agentic_etl/quality/`).
- **Agent:** `agent/tool_registry.py` (§9.2 metadata), `agent/graph_repair.py` (LangGraph), `agent/llm_planner.py` (structured OpenAI plan).
- **Persistence:** `incidents`, `audit_events`, `quarantine_orders` (see architecture §12).
