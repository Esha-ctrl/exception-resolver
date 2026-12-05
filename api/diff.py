"""What a proposal would change in the ERP, read live from the ERP: before -> after."""

from __future__ import annotations

from typing import Any

from common.proposal import ResolutionProposal
from erp.base import ERPAdapter, NotFoundError

# Actions with an ERP write tool behind the executor; the rest are recorded, not written.
EXECUTABLE = {
    "update_receipt_date",
    "request_recount",
    "post_inventory_adjustment",
    "update_sales_order",
    "create_rfq",
}
DRAFTS = {"draft_customer_notice", "draft_decline"}
MANUAL = {"split_delivery", "reallocate_stock"}  # approved here, executed by hand in Odoo


def _row(record: str, field: str, before: Any, after: Any) -> dict[str, Any]:
    return {"record": record, "field": field, "before": before, "after": after}


def compute_diff(proposal: ResolutionProposal, erp: ERPAdapter) -> dict[str, Any]:
    """Returns {"kind": write|draft|manual|none, "changes": [...], "note": str}."""
    a, p = proposal.action, proposal.params
    try:
        if a == "update_receipt_date":
            po = erp.get_purchase_order(p["purchase_order"])
            return {
                "kind": "write",
                "changes": [
                    _row(po.name, "expected receipt date", str(po.expected_date), p["new_date"])
                ],
                "note": "The PO and its open receipt move to the new date.",
            }
        if a == "request_recount":
            return {
                "kind": "write",
                "changes": [_row(p["sku"], "recount request (To-Do)", None, p.get("reason", ""))],
                "note": "Creates a To-Do activity for the warehouse; stock does not change.",
            }
        if a == "post_inventory_adjustment":
            level = erp.get_stock_level(p["sku"])
            return {
                "kind": "write",
                "changes": [_row(p["sku"], "on hand", level.on_hand, p["counted_qty"])],
                "note": "Posts an inventory adjustment in WH/Stock.",
            }
        if a == "update_sales_order":
            so = erp.get_sales_order(p["sales_order"])
            changes = []
            if p.get("qty") is not None:
                line = next((ln for ln in so.lines if ln.sku == p.get("sku")), None)
                changes.append(
                    _row(f"{so.name} / {p.get('sku')}", "quantity", line and line.qty, p["qty"])
                )
            if p.get("commitment_date"):
                changes.append(
                    _row(so.name, "commitment date", str(so.commitment_date), p["commitment_date"])
                )
            return {"kind": "write", "changes": changes, "note": "Changes a confirmed order."}
        if a == "create_rfq":
            return {
                "kind": "write",
                "changes": [
                    _row(
                        "new RFQ",
                        f"{p['vendor_ref']} / {p['sku']}",
                        None,
                        f"{p['qty']:g} units, expected {p['expected_date']}",
                    )
                ],
                "note": "Creates a draft request for quotation at the vendor's listed price.",
            }
        if a in DRAFTS:
            target = ", ".join(p.get("sales_orders") or [p.get("sales_order", "")])
            text = p.get("message") or p.get("reason") or ""
            return {
                "kind": "draft",
                "changes": [_row(target, "draft text", None, text)],
                "note": "Saved as a draft for a person to send; nothing changes in the ERP.",
            }
        if a in MANUAL:
            return {
                "kind": "manual",
                "changes": [
                    _row(p.get("sales_order") or p.get("from_sales_order", ""), k, None, v)
                    for k, v in p.items()
                    if k != "sales_order"
                ],
                "note": "No ERP write exists for this action yet: approving records the "
                "decision; execute it by hand in Odoo.",
            }
    except NotFoundError as exc:
        return {"kind": "none", "changes": [], "note": f"Cannot show changes: {exc}"}
    return {"kind": "none", "changes": [], "note": "Nothing changes in the ERP."}
