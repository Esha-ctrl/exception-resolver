"""Pick the ERP backend: ERP_BACKEND=odoo (default) or memory."""

from __future__ import annotations

import os

from erp.base import ERPAdapter


def get_erp(backend: str | None = None) -> ERPAdapter:
    backend = (backend or os.environ.get("ERP_BACKEND", "odoo")).lower()
    if backend == "memory":
        from erp.memory_adapter import InMemoryAdapter

        return InMemoryAdapter()
    if backend == "odoo":
        from erp.odoo_adapter import OdooAdapter

        return OdooAdapter()
    raise ValueError(f"unknown ERP_BACKEND {backend!r} (use odoo or memory)")
