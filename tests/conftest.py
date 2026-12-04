from __future__ import annotations

import socket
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
    return OdooAdapter(client)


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
