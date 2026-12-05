from __future__ import annotations

import os
import socket

os.environ["TRACING"] = "0"  # tests never send traces, even with Langfuse keys in .env
import xmlrpc.client
from urllib.parse import urlparse

import pytest

from erp.base import ERPAdapter
from erp.memory_adapter import InMemoryAdapter
from erp.seed_data import SeedSpec, build_seed


@pytest.fixture(scope="session")
def spec() -> SeedSpec:
    return build_seed()


def _odoo_adapter(spec: SeedSpec) -> ERPAdapter:
    from erp.odoo_adapter import OdooAdapter
    from erp.odoo_client import OdooClient, OdooConfig
    from erp.seed_odoo import is_seeded

    cfg = OdooConfig.from_env()
    parsed = urlparse(cfg.url)
    try:
        socket.create_connection((parsed.hostname, parsed.port or 80), timeout=2).close()
        client = OdooClient(cfg)
    except (OSError, xmlrpc.client.Error, PermissionError) as exc:
        pytest.skip(f"Odoo not reachable at {cfg.url} ({exc}); run `make up && make seed`")
    if not is_seeded(client, spec):
        pytest.skip("Odoo is running but not seeded; run `make seed`")
    odoo = OdooAdapter(client)
    fresh = InMemoryAdapter(spec)
    for method in (
        "list_purchase_orders",
        "list_sales_orders",
        "list_stock_levels",
        "list_recount_requests",
    ):
        if getattr(odoo, method)() != getattr(fresh, method)():
            pytest.skip(
                "Odoo data has changed since seeding (e.g. by `make worker`); "
                "run `make reset` to test against fresh seed data"
            )
    return odoo


@pytest.fixture
def db():
    """A connection to the app DB inside a fresh, throwaway schema."""
    import uuid

    import psycopg

    from appdb.store import connect, init_schema
    from common.env import load_env

    load_env()
    schema = f"test_{uuid.uuid4().hex[:10]}"
    try:
        conn = connect(schema=schema)
    except psycopg.OperationalError as exc:
        if os.environ.get("REQUIRE_APP_DB"):  # CI: a missing DB must fail, not skip
            raise
        pytest.skip(f"app DB not reachable ({str(exc).splitlines()[0]}); run `make up`")
    init_schema(conn)
    yield conn
    conn.execute(f'DROP SCHEMA "{schema}" CASCADE')
    conn.close()


@pytest.fixture(scope="session")
def memory_adapter(spec: SeedSpec) -> ERPAdapter:
    return InMemoryAdapter(spec)


@pytest.fixture(scope="session")
def odoo_adapter(spec: SeedSpec) -> ERPAdapter:
    return _odoo_adapter(spec)


@pytest.fixture(
    scope="session",
    params=["memory", pytest.param("odoo", marks=pytest.mark.odoo)],
)
def adapter(request) -> ERPAdapter:
    return request.getfixturevalue(f"{request.param}_adapter")
