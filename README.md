# Exception Resolver

[![CI](https://github.com/Esha-ctrl/exception-resolver/actions/workflows/ci.yml/badge.svg)](https://github.com/Esha-ctrl/exception-resolver/actions/workflows/ci.yml)

Agents that investigate **simulated** supply chain exceptions (late inbound shipments, stock mismatches, customer order changes) in an ERP (Odoo), propose typed resolutions, and route them through a deterministic policy engine with human approval, plus an evaluation suite running in CI.

> **Status:** in progress. Milestones 1 (ERP, seed, adapters) and 2 (simulator, single agent end to end, policy, approvals, audit) are done. Milestone 3 (evals in CI) is in progress: dataset, runner, metrics, report and CI exist; the test split is not frozen yet (waiting for the second hand review of 40 labels).

## Results

Test-split results: not measured yet. Reported numbers will come only from the held-out test split (Milestone 4), each linked to a file in `results/`.

Development runs on the dev split are in [results/REPORT.md](results/REPORT.md). They are used to build and tune the agent, so they are not reported results.

## What exists so far

- **ERP:** Odoo Community 18.0 + PostgreSQL 16 in Docker Compose (pinned images), Inventory, Purchase and Sales installed **without demo data**, plus a deterministic seed: 30 products (€5 to €800), 8 vendors, 12 customers, 20 purchase orders, 30 sales orders. All companies are fictional.
- **`ERPAdapter`** ([erp/base.py](erp/base.py)): reads plus five writes (receipt date, recount request, inventory adjustment, sales order change, draft RFQ), implemented for Odoo (XML-RPC) and in memory. The same contract tests run on both.
- **Simulator** ([simulator/](simulator/)): reproducible simulated exceptions in English and German, with missing or conflicting information as noise, and a ground-truth label per case computed from the rules in [docs/labelling.md](docs/labelling.md). The agent never sees the label.
- **MCP server** ([mcp_server/server.py](mcp_server/server.py)): ERP tools with a scope per caller. Agents only get read tools.
- **Single agent** ([agents/single_agent.py](agents/single_agent.py)): a LangGraph loop that investigates through the MCP tools and submits a typed `ResolutionProposal` (action, parameters, rationale, evidence). Models are called through LiteLLM.
- **Policy engine** ([policy/](policy/)): deterministic risk tiers and checks, with thresholds in `policy/config.yaml`.
- **Evals** ([evals/](evals/)): 200 simulated cases split into dev (80) and test (120), with at least 15 cases per resolution action, stratified by type and action; a runner that gives each case a fresh in-memory ERP, enforces `MAX_EVAL_COST_EUR` and writes `results/*.json` with commit, model, split hash and cost; metrics with 95% bootstrap confidence intervals and a per-type breakdown ([design: D10](docs/decisions.md)).
- **CI** ([.github/workflows](.github/workflows)): lint and all non-Odoo tests on every push, with no LLM calls; a 20-case eval smoke run on manual dispatch or on PRs labelled `run-evals`.
- **Worker** ([worker/run.py](worker/run.py)): executes Tier 0/1 proposals that pass policy and queues everything else for a person, writing every step to the audit log.

See [docs/architecture.md](docs/architecture.md) for the flow.

## Safety design

Safety is enforced in code, not in prompts:

- Agents have **no write tools** and no way to create approvals.
- Every ERP write needs an **approval token**. The policy engine may issue one only for Tier 0/1; Tier 2 needs a person. Tokens are single-use, expire, and are bound to the action and its exact parameters. The MCP server checks them on the server side.
- **Tier 3** (cancelling orders, deleting records, changing prices) has no action, ERP method or tool at all.
- Tests: [tests/test_mcp_server.py](tests/test_mcp_server.py), [tests/test_approvals.py](tests/test_approvals.py), [tests/test_worker.py](tests/test_worker.py).

Prompt-injection results: not measured yet (Milestone 5).

## Run it locally

Prerequisites: Docker (running), uv, GNU Make; see [PREREQUISITES.md](PREREQUISITES.md). Running the agent needs an Anthropic API key in `.env` (copy `.env.example`).

```bash
git clone https://github.com/Esha-ctrl/exception-resolver.git
cd exception-resolver
make install                 # Python deps via uv
make up                      # Odoo, its Postgres, the app Postgres (first run: a few minutes)
make seed                    # deterministic seed data
make test                    # all tests; no LLM calls
make simulate N=10 SEED=1    # queue 10 simulated exceptions
make worker                  # agent -> policy -> execute or queue (calls the LLM; costs a few cents)
make eval SPLIT=dev LIMIT=20  # eval run on the in-memory ERP (calls the LLM; capped by MAX_EVAL_COST_EUR)
make report                  # results/REPORT.md from the newest results files
```

- Odoo UI: <http://localhost:8069>, user `admin`, password `admin` (local development only).
- `make reset` wipes Odoo **and** the app database, then reseeds. `make seed` refuses to seed twice.
- `make test` skips tests that need a service which isn't running, and says why. After `make worker` has changed Odoo, the Odoo contract tests skip until you run `make reset`.
- `make help` lists all targets.

## Docs

- [Architecture](docs/architecture.md)
- [Labelling rules](docs/labelling.md)
- [Decision records](docs/decisions.md)
- [Prerequisites](PREREQUISITES.md)
