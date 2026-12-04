# Exception Resolver

Agents that investigate **simulated** supply chain exceptions (late inbound shipments, stock mismatches, customer order changes) in an ERP (Odoo), propose typed resolutions, and route them through a deterministic policy engine with human approval, plus an evaluation suite running in CI.

> **Status:** in progress. Milestone 1 (ERP running, seeded, adapters) done. No agent results measured yet.

## Results

Not measured yet. Every number here will link to a file in `results/`.

## What exists so far

- **Odoo Community 18.0 + PostgreSQL 16** in Docker Compose, image tags pinned. Inventory, Purchase and Sales are installed **without demo data**.
- **Deterministic seed** ([erp/seed_data.py](erp/seed_data.py)): 1 warehouse, 30 products (€5 to €800, fast and slow movers), 8 vendors (each product has a preferred and an alternative vendor with lead times), 12 customers, 20 confirmed purchase orders and 30 confirmed sales orders over the 4 weeks after a fixed anchor date, plus starting stock. All companies are fictional.
- **`ERPAdapter` interface** ([erp/base.py](erp/base.py)) with typed records keyed by business keys (SKU, partner ref, order name):
  - `OdooAdapter`: Odoo's XML-RPC external API.
  - `InMemoryAdapter`: same behaviour, built from the same seed, for fast tests and CI.
- **Contract tests** ([tests/test_erp_contract.py](tests/test_erp_contract.py)) run the same assertions against both adapters, plus a test that both return identical records.

## Run it locally

Prerequisites: Docker (running), uv, GNU Make; see [PREREQUISITES.md](PREREQUISITES.md).

```bash
git clone https://github.com/Esha-ctrl/exception-resolver.git
cd exception-resolver
make install   # Python deps via uv
make up        # Odoo + Postgres; first run pulls images and installs modules (a few minutes)
make seed      # deterministic seed data
make test      # unit + contract tests on both adapters, no LLM calls
```

- Odoo UI: <http://localhost:8069>, user `admin`, password `admin` (local development only).
- `make reset` wipes Odoo and reseeds from scratch. `make seed` refuses to seed twice.
- `make test` skips the Odoo tests (and says why) if Odoo isn't running. `make help` lists all targets.
- Settings: defaults work out of the box. To change them, copy `.env.example` to `.env` (Docker Compose reads it) and export the same variables for Python.

## Docs

- [Decision records](docs/decisions.md)
- [Prerequisites](PREREQUISITES.md)
