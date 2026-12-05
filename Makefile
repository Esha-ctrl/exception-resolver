# Recipes use only commands that work in both sh and Windows cmd.
.DEFAULT_GOAL := help
.PHONY: help install up down reset seed simulate worker eval report check-readme judge replay replay-traces api ui ui-install test test-unit lint fmt

N ?= 10
SEED ?= 1
ERP ?= odoo
SPLIT ?= dev
VARIANT ?= single
LIMIT ?=

help:  ## List targets
	@uv run python -c "import re;[print(f'{m[0]:<12}{m[1]}') for m in re.findall(r'^([a-z-]+):.*?## (.*)$$', open('Makefile').read(), re.M)]"

install:  ## Install Python dependencies (uv)
	uv sync

up:  ## Start Odoo, its Postgres and the app Postgres (first run installs Odoo modules)
	docker compose up -d --wait

down:  ## Stop containers (data is kept)
	docker compose down

reset:  ## Wipe ALL data (Odoo + app DB), start fresh and reseed
	docker compose down -v
	docker compose up -d --wait
	uv run python -m erp.seed_odoo

seed:  ## Write the deterministic seed data into Odoo
	uv run python -m erp.seed_odoo

simulate:  ## Queue N simulated exceptions (make simulate N=10 SEED=1 ERP=odoo|memory)
	uv run python -m simulator.run --n $(N) --seed $(SEED) --erp $(ERP)

worker:  ## Process queued exceptions (VARIANT=single|multi): agent -> policy -> execute or queue (uses the LLM)
	uv run python -m worker.run --variant $(VARIANT)

eval:  ## Run an eval (make eval SPLIT=dev VARIANT=single LIMIT=20); capped by MAX_EVAL_COST_EUR
	uv run python -m evals.runner --split $(SPLIT) --variant $(VARIANT) $(if $(LIMIT),--limit $(LIMIT),)

report:  ## Write results/REPORT.md from the newest results file per variant and split
	uv run python -m evals.report

check-readme:  ## Fail if a number in the README's results sections is not in results/
	uv run python -m evals.check_readme

judge:  ## Rationale-quality judge over an eval results file (make judge RESULTS=results/<run>.json)
	uv run python -m evals.judge run --results $(RESULTS)

replay:  ## Export the demo runs in replay/ as static JSON (no LLM calls); open replay/index.html
	uv run python -m replay.export

replay-traces:  ## Export the single vs multi Langfuse traces shown in replay/ (needs Langfuse keys)
	uv run python -m replay.export_traces

api:  ## Approval API on http://localhost:8000 (uses ERP_BACKEND, default odoo)
	uv run uvicorn api.app:app --port 8000

ui-install:  ## Install the approval UI's npm packages
	cd ui && npm ci

ui:  ## Approval UI on http://localhost:5173 (run `make api` too)
	cd ui && npm run dev

test:  ## Unit + contract tests on both adapters (Odoo tests skip if Odoo is down); no LLM calls
	uv run pytest -q -rs

test-unit:  ## Tests that need no Odoo (used in CI)
	uv run pytest -q -m "not odoo"

lint:  ## Ruff lint + format check
	uv run ruff check .
	uv run ruff format --check .

fmt:  ## Auto-format
	uv run ruff format .
	uv run ruff check --fix .
