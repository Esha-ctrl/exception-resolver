"""Minimal client for Odoo 18.0's XML-RPC external API (stdlib only).

Docs: https://www.odoo.com/documentation/18.0/developer/reference/external_api.html
"""

from __future__ import annotations

import os
import xmlrpc.client
from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class OdooConfig:
    url: str = "http://localhost:8069"
    db: str = "erp"
    user: str = "admin"
    password: str = "admin"

    @classmethod
    def from_env(cls) -> OdooConfig:
        return cls(
            url=os.environ.get("ODOO_URL", cls.url),
            db=os.environ.get("ODOO_DB", cls.db),
            user=os.environ.get("ODOO_USER", cls.user),
            password=os.environ.get("ODOO_PASSWORD", cls.password),
        )


class OdooClient:
    def __init__(self, config: OdooConfig | None = None, timeout: float = 30.0) -> None:
        self.config = config or OdooConfig.from_env()
        transport = _TimeoutTransport(timeout)
        common = xmlrpc.client.ServerProxy(
            f"{self.config.url}/xmlrpc/2/common", transport=transport, allow_none=True
        )
        self.uid = common.authenticate(self.config.db, self.config.user, self.config.password, {})
        if not self.uid:
            raise PermissionError(f"Odoo login failed for user {self.config.user!r}")
        self._models = xmlrpc.client.ServerProxy(
            f"{self.config.url}/xmlrpc/2/object", transport=transport, allow_none=True
        )

    def call(self, model: str, method: str, *args: Any, **kwargs: Any) -> Any:
        return self._models.execute_kw(
            self.config.db, self.uid, self.config.password, model, method, list(args), kwargs
        )

    def action(self, model: str, method: str, ids: list[int], **kwargs: Any) -> Any:
        """Call a button/action method. Many return None, which Odoo's XML-RPC layer cannot
        marshal; the method has already run (and committed) when that fault is raised."""
        try:
            return self.call(model, method, ids, **kwargs)
        except xmlrpc.client.Fault as exc:
            if "cannot marshal None" in exc.faultString:
                return None
            raise

    def search_read(
        self, model: str, domain: list, fields: list[str], order: str | None = None
    ) -> list[dict[str, Any]]:
        kwargs: dict[str, Any] = {"fields": fields}
        if order:
            kwargs["order"] = order
        return self.call(model, "search_read", domain, **kwargs)


class _TimeoutTransport(xmlrpc.client.Transport):
    def __init__(self, timeout: float) -> None:
        super().__init__()
        self._timeout = timeout

    def make_connection(self, host):  # type: ignore[override]
        conn = super().make_connection(host)
        conn.timeout = self._timeout
        return conn
