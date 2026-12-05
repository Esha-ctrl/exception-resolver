"""ERP MCP server (FastMCP) with a tool scope per caller.

Scopes:
  single     all read tools (single-agent baseline)
  inbound    reads for late shipments (POs, receipts, vendors, products, stock, sales orders)
  inventory  reads for stock mismatches (products, stock, recount requests)
  order      reads for order changes (sales orders, customers, products, stock, receipts)
  executor   write tools only; every write needs a valid approval_id (appdb/approvals.py)

Agents only ever get read scopes. The executor scope is used by the worker after the policy
engine or a human has issued an approval. Even then the token is checked and consumed here,
on the server side, so a caller cannot reuse it or change the approved parameters.

Run (stdio): python -m mcp_server.server --scope single
"""

from __future__ import annotations

import argparse
from collections.abc import Callable
from datetime import date
from typing import Any

from mcp.server.fastmcp import FastMCP

from appdb import store
from appdb.approvals import ApprovalError, consume_approval
from erp.base import ERPAdapter

READ_SCOPES: dict[str, set[str]] = {
    "inbound": {
        "get_purchase_order",
        "list_purchase_orders",
        "list_receipts",
        "get_vendor",
        "list_vendors",
        "get_product",
        "get_stock_level",
        "list_sales_orders",
        "get_sales_order",
    },
    "inventory": {"get_product", "get_stock_level", "list_recount_requests"},
    "order": {
        "get_sales_order",
        "list_sales_orders",
        "get_customer",
        "get_product",
        "get_stock_level",
        "list_receipts",
        "get_purchase_order",
    },
}
READ_SCOPES["single"] = set().union(*READ_SCOPES.values())
WRITE_TOOLS = {
    "update_receipt_date",
    "request_recount",
    "post_inventory_adjustment",
    "update_sales_order",
    "create_rfq",
}
SCOPES = {*READ_SCOPES, "executor"}


def _dump(x: Any) -> Any:
    if isinstance(x, list):
        return [_dump(i) for i in x]
    return x.model_dump(mode="json") if hasattr(x, "model_dump") else x


def build_server(
    scope: str, erp: ERPAdapter, conn_factory: Callable[[], Any] | None = None
) -> FastMCP:
    if scope not in SCOPES:
        raise ValueError(f"unknown scope {scope!r}; use one of {sorted(SCOPES)}")
    mcp = FastMCP(f"erp-{scope}")
    allowed = WRITE_TOOLS if scope == "executor" else READ_SCOPES[scope]

    def tool(fn):
        if fn.__name__ in allowed:
            mcp.tool()(fn)
        return fn

    # ---- read tools -----------------------------------------------------------------------

    @tool
    def get_purchase_order(name: str) -> dict:
        """Get a purchase order by name (e.g. PO0004): vendor, state, expected date, lines."""
        return _dump(erp.get_purchase_order(name))

    @tool
    def list_purchase_orders(vendor_ref: str | None = None, sku: str | None = None) -> list:
        """List open (confirmed, not fully received) purchase orders, optionally filtered."""
        return _dump(erp.list_purchase_orders(vendor_ref=vendor_ref, sku=sku))

    @tool
    def list_receipts(purchase_order: str | None = None) -> list:
        """List open inbound receipts with scheduled dates, optionally for one purchase order."""
        return _dump(erp.list_receipts(purchase_order=purchase_order))

    @tool
    def get_vendor(ref: str) -> dict:
        """Get a vendor by reference (e.g. V03)."""
        return _dump(erp.get_vendor(ref))

    @tool
    def list_vendors() -> list:
        """List all vendors."""
        return _dump(erp.list_vendors())

    @tool
    def get_product(sku: str) -> dict:
        """Get a product: name, unit cost, sale price, suppliers (preferred first) with price
        and lead time in days."""
        return _dump(erp.get_product(sku))

    @tool
    def get_stock_level(sku: str) -> dict:
        """Stock for a SKU: on_hand, incoming (open receipts), outgoing (open deliveries)."""
        level = erp.get_stock_level(sku)
        return {**_dump(level), "forecast": level.forecast}

    @tool
    def list_recount_requests() -> list:
        """Open recount requests."""
        return _dump(erp.list_recount_requests())

    @tool
    def get_sales_order(name: str) -> dict:
        """Get a sales order by name (e.g. SO0012): customer, state, commitment date, lines."""
        return _dump(erp.get_sales_order(name))

    @tool
    def list_sales_orders(customer_ref: str | None = None, sku: str | None = None) -> list:
        """List open (confirmed, not fully delivered) sales orders, optionally filtered."""
        return _dump(erp.list_sales_orders(customer_ref=customer_ref, sku=sku))

    @tool
    def get_customer(ref: str) -> dict:
        """Get a customer by reference (e.g. C05)."""
        return _dump(erp.get_customer(ref))

    # ---- write tools (executor scope only, approval required) -----------------------------

    def _guarded(action: str, params: dict, approval_id: str | None, run: Callable[[], Any]):
        conn = conn_factory() if conn_factory else store.connect()
        try:
            try:
                approval = consume_approval(
                    conn, approval_id=approval_id, action=action, params=params
                )
            except ApprovalError as exc:
                store.audit(
                    conn,
                    "write_denied",
                    "mcp",
                    detail={"action": action, "params": params, "reason": str(exc)},
                )
                raise
            result = _dump(run())
            store.audit(
                conn,
                "write_executed",
                "mcp",
                proposal_id=approval["proposal_id"],
                detail={"action": action, "params": params, "issued_by": approval["issued_by"]},
            )
            return result
        finally:
            if not conn_factory:
                conn.close()

    @tool
    def update_receipt_date(purchase_order: str, new_date: str, approval_id: str) -> dict:
        """Move the expected date of an open purchase order and its receipt. Needs approval."""
        params = {"purchase_order": purchase_order, "new_date": new_date}
        return _guarded(
            "update_receipt_date",
            params,
            approval_id,
            lambda: erp.update_receipt_date(purchase_order, date.fromisoformat(new_date)),
        )

    @tool
    def request_recount(sku: str, reason: str, approval_id: str) -> dict:
        """Request a physical recount of a SKU. Needs approval."""
        return _guarded(
            "request_recount",
            {"sku": sku, "reason": reason},
            approval_id,
            lambda: erp.request_recount(sku, reason),
        )

    @tool
    def post_inventory_adjustment(sku: str, counted_qty: float, approval_id: str) -> dict:
        """Set on-hand stock to the counted quantity. Needs approval (Tier 2: a human)."""
        return _guarded(
            "post_inventory_adjustment",
            {"sku": sku, "counted_qty": counted_qty},
            approval_id,
            lambda: erp.post_inventory_adjustment(sku, counted_qty),
        )

    @tool
    def update_sales_order(
        sales_order: str,
        approval_id: str,
        sku: str | None = None,
        qty: float | None = None,
        commitment_date: str | None = None,
    ) -> dict:
        """Change a sales order line quantity and/or the commitment date. Needs approval."""
        params = {
            "sales_order": sales_order,
            "sku": sku,
            "qty": qty,
            "commitment_date": commitment_date,
        }
        return _guarded(
            "update_sales_order",
            params,
            approval_id,
            lambda: erp.update_sales_order(
                sales_order,
                sku=sku,
                qty=qty,
                commitment_date=date.fromisoformat(commitment_date) if commitment_date else None,
            ),
        )

    @tool
    def create_rfq(
        vendor_ref: str, sku: str, qty: float, expected_date: str, approval_id: str
    ) -> dict:
        """Create a draft RFQ at the vendor's listed price. Needs approval (Tier 2: a human)."""
        params = {"vendor_ref": vendor_ref, "sku": sku, "qty": qty, "expected_date": expected_date}
        return _guarded(
            "create_rfq",
            params,
            approval_id,
            lambda: erp.create_rfq(vendor_ref, sku, qty, date.fromisoformat(expected_date)),
        )

    return mcp


def main() -> None:
    from common.env import load_env
    from common.erp_factory import get_erp

    load_env()
    ap = argparse.ArgumentParser()
    ap.add_argument("--scope", required=True, choices=sorted(SCOPES))
    args = ap.parse_args()
    build_server(args.scope, get_erp()).run("stdio")


if __name__ == "__main__":
    main()
