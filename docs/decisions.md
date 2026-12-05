# Decision records

Short records: what was decided, why, and what else was considered.

## D1: uv + ruff + pytest, no packaging (2026-12-04)

- **What:** Python 3.12 managed by uv; `package = false` and pytest `pythonpath = ["."]`, so top-level folders (`erp/`, `simulator/`, ...) import directly.
- **Why:** fewest moving parts for a single-repo app; uv gives a lockfile and fast CI installs.
- **Alternatives:** Poetry (slower, more config); a `src/` package layout (more ceremony than this repo needs).

## D2: Odoo external API over stdlib `xmlrpc.client` (2026-12-04)

- **What:** `OdooAdapter` and the seeder talk to Odoo 18.0 via its XML-RPC external API using Python's standard library.
- **Why:** it is the documented external API for 18.0 and needs no extra dependency.
- **Alternatives:** OdooRPC / odoo-client-lib (extra dependency, thin wrappers over the same API).
- **Revisit:** before any Odoo upgrade, check the external API docs for that version.
- **Note:** Odoo's XML-RPC layer cannot return `None`, so action methods (`button_confirm`, `action_confirm`, `action_apply_inventory`) raise a "cannot marshal None" fault *after* they have run. `OdooClient.action()` treats that fault as success.

## D3: Fixed anchor date for the seed (2026-12-04)

- **What:** all seed dates are offsets from `ANCHOR_DATE = 2027-01-04`, generated with `random.Random(1)`. The anchor stands for "today" in the simulator.
- **Why:** dates relative to the real clock would change the dataset (and the eval labels) every day; a fixed anchor makes every run identical.
- **Alternatives:** anchor on the current date (realistic in the Odoo UI, but not reproducible).

## D4: Business keys, not database ids (2026-12-04)

- **What:** adapters identify records by SKU, partner ref (`V01`, `C01`), order name (`PO0001`, `SO0001`) and receipt name (`WH/IN/00001`). The seeder sets these explicitly in Odoo.
- **Why:** Odoo ids depend on insertion history; business keys are identical in Odoo and in memory, so contract tests can compare whole records, and they are what a planner (and the agent) would quote.
- **Alternatives:** exposing Odoo ids (would tie agents and eval labels to one database instance).

## D5: Seeding is one-shot; reset recreates the database (2026-12-04)

- **What:** `make seed` refuses to run on an already seeded database; `make reset` drops the Docker volumes and reseeds.
- **Why:** guarantees every run starts from exactly the same state, without writing an "undo everything" routine.
- **Alternatives:** an idempotent upsert seeder (more code, and leftovers from earlier runs could leak in).

## D6: Anthropic models via LiteLLM; Haiku 5.5 for development, Sonnet 5.5 for the final run (2026-12-05)

- **What:** `MODEL_AGENT=claude-haiku-5-5` (and `MODEL_JUDGE`) during development and CI smoke runs; the single final test-split comparison in M4 runs on `claude-sonnet-5-5`, same model for both variants. Calls go through LiteLLM (`langchain-litellm` inside LangGraph). Budget: EUR 10-20 per month, enforced per run by `MAX_EVAL_COST_EUR`.
- **Why:** fits the budget while keeping a stronger model for the reported numbers. LiteLLM 1.112.2 lists both models with Anthropic's list prices, so cost per call comes from LiteLLM as the brief planned.
- **Known API constraints to respect:** Sonnet 5.5 rejects forced `tool_choice` (`any`/`tool`) and non-default `temperature`; the final proposal therefore uses structured output, not a forced tool call.
- **Alternatives:** Opus 5.5 for the final run (roughly twice Sonnet's price; over budget for a full comparison); `langchain-anthropic` directly (kept as the fallback if LiteLLM falls behind the API).

## D7: Langfuse Cloud, EU region (2026-12-05)

- **What:** tracing goes to Langfuse Cloud's EU region (`https://cloud.langfuse.com`), free Hobby tier.
- **Why:** EU data region (the user is in Germany); no extra containers to run.
- **Alternatives:** self-hosted Langfuse v3 (needs ClickHouse, Redis and MinIO locally); Arize Phoenix (fallback named in the brief).
