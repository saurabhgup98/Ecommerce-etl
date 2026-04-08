.PHONY: demo test lint metrics-hint
demo:
	python -m agentic_etl.demo_harness

test:
	pytest -q

lint:
	ruff check src tests

metrics-hint:
	@echo "See docs/DEMO.md — use agentic_etl.benchmarks.record_metrics"
