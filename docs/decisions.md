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
