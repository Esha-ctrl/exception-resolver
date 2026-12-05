# Recipes use only commands that work in both sh and Windows cmd.
.DEFAULT_GOAL := help
.PHONY: help install up down reset seed test test-unit lint fmt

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
