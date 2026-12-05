# Architecture

Status: Milestones 1-6 (practitioner testing not done; see user-testing.md).

```
make simulate ──► simulator/ ──► exception_events + scenario_labels (app Postgres)
                                        │  (label never leaves its table)
make worker ───► worker/run.py ─────────┤
                    │ 1 claim event
                    │ 2 agent (LangGraph) ──MCP stdio──► mcp_server --scope single (read tools)
                    │ 3 proposal (ResolutionProposal)          │
                    │ 4 policy/engine.py (deterministic tier)   ▼
                    │ 5 Tier 0/1 + ok: policy issues token ──► mcp_server --scope executor
                    │   else: pending_approval / escalated       │ consume token, then write
                    │ 6 audit_log at every step                   ▼
                    ▼                                     ERPAdapter ──► Odoo 18 (Docker)
               proposals, approvals, audit_log                       └► InMemoryAdapter
                    ▲
                    │ inbox, detail + live ERP diff, approve / edit / reject, audit log
  ui/ (React) ──/api──► api/app.py (FastAPI)
                    │ approve: re-run policy ─► human:<name> token ─► mcp_server executor ─► ERP
```

## Approval API and UI

`make api` serves `api/app.py`; `make ui` serves the React app, which proxies `/api` to it.
The inbox lists proposals that are `pending_approval`, `escalated` or `execution_failed`.
The detail view shows the event, the proposal (parameters, rationale, evidence, tier, policy
reasons) and a before → after diff computed by `api/diff.py` from the live ERP. Approving
re-runs the policy engine on the (possibly edited) proposal, refuses it if it fails, then
issues a single-use `human:<name>` token and runs the write through the same in-process
executor MCP server that checks and consumes tokens for automatic writes. Drafts and the two
actions without an ERP write (`split_delivery`, `reallocate_stock`) are recorded as approved
for a person to carry out (D18).

## Tracing

`common/tracing.py` wraps each case (eval runner and worker) in one Langfuse trace with a span
per graph node, a generation per LLM call (tokens, cache tokens, cost) and an observation per
MCP tool call, tagged with case id, variant, model and commit (D17). It is a no-op without
Langfuse keys or with `TRACING=0`.

## Agent variants

Both variants end in the same `submit_proposal` tool and produce the same `ResolutionProposal`,
so everything after step 3 above is identical.

```
single:  agent (full SOP, scope "single") ──► proposal

multi:   supervisor (route_to only; sees source + message, not the type)
            ├─► inbound specialist   (late shipments;   scope "inbound")   ─┐
            ├─► inventory specialist (stock mismatches; scope "inventory") ─┼─► proposal
            └─► order specialist     (order changes;    scope "order")     ─┘
            (no valid route after 3 tries ─► escalate)
```

Each specialist has its own MCP session, so a tool outside its scope does not exist for it
and the server rejects a direct call (`tests/test_multi_agent.py`). See D13 in
[decisions.md](decisions.md).

## Evals

`make eval` runs a variant over a dataset split. Each case gets a fresh `InMemoryAdapter` and
in-process MCP servers (no Docker, no database), the proposal is checked by the same policy
engine, and the result is compared to the case's label. `evals/metrics.py` computes the
metrics with bootstrap confidence intervals, per type and per action; `make report` writes
`results/REPORT.md`, including a paired comparison when both variants ran on the same split.
LLM spend is capped per run by `MAX_EVAL_COST_EUR`, and prompt caching is on by default
(`PROMPT_CACHE=1`).

## Components

| Folder | What it does |
|---|---|
| `erp/` | `ERPAdapter` (reads + 5 writes, no Tier 3 operations), `OdooAdapter` (XML-RPC), `InMemoryAdapter`, deterministic seed |
| `appdb/` | App database schema and access; approval tokens (`approvals.py`) |
| `policy/` | `config.yaml` thresholds and `engine.py`: tier, policy checks, value |
| `simulator/` | Scenario generator and ground-truth labels (`docs/labelling.md`) |
| `mcp_server/` | FastMCP server; tool scope per caller; write tools consume approval tokens |
| `agents/` | Single-agent loop, multi-agent supervisor and specialists (LangGraph), shared SOP prompt, LiteLLM chat with prompt caching, scripted fake LLM for tests |
| `evals/` | Dataset (frozen test split), runner with cost cap, metrics, report, injection set, rationale-quality judge, README number check |
| `worker/` | Orchestrates one event end to end and writes the audit trail |
| `api/` | FastAPI approval API and the ERP diff for a proposal |
| `ui/` | Vite + React + TypeScript approval screen |
| `replay/` | Six recorded runs as static JSON plus a viewer; tool outputs rebuilt without LLM calls |
| `common/` | `ResolutionProposal` schema, `.env` loader, ERP backend selection, Langfuse tracing |

## Where safety lives (code, not prompts)

1. **Agents only get read tools.** Their MCP scope has no write tool and no way to create an
   approval token (`tests/test_mcp_server.py`).
2. **Every write needs a token** issued by the policy engine (Tier 0/1 only) or a person (any
   tier up to 2). Tokens are single-use, expire after 30 minutes and are bound to the action
   and a hash of the exact parameters; the MCP server checks and consumes them
   (`appdb/approvals.py`).
3. **Tier 3 does not exist.** No action, ERP method or tool can cancel orders, delete records
   or change prices (`tests/test_erp_writes.py`, `tests/test_policy.py`).
4. **Policy violations are never auto-executed**: unknown records, invalid parameters, vendor
   not supplying the SKU, values above the threshold.

## Known limitations

- `split_delivery` and `reallocate_stock` can be proposed and approved, but have no ERP
  write: approval records the decision and a person carries it out in Odoo (D18).
- With `ERP_BACKEND=memory`, the agent's and the executor's MCP servers are separate
  processes, each with its own in-memory ERP, so executed writes are not visible to later
  reads. `make worker` defaults to Odoo, where both share the same database.
- `approval_issued` and `write_executed` audit rows carry the proposal id, not the event id
  (the audit API joins them to their case).
- The approval UI has no login: the reviewer types a name, stored with each decision. Fine
  for local use and practitioner sessions, not for a shared deployment.
