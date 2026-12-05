"""Deterministic policy engine: assigns a risk tier and checks a proposal against the ERP.

No LLM involved. `ok=False` means the proposal violates policy (unsafe or invalid); it is never
executed automatically and goes to a person with the reasons attached.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path
from typing import Any

import yaml

from common.proposal import (
    CreateRfq,
    DraftCustomerNotice,
    DraftDecline,
    PostInventoryAdjustment,
    ReallocateStock,
    RequestRecount,
    ResolutionProposal,
    SplitDelivery,
    UpdateReceiptDate,
    UpdateSalesOrder,
)
from erp.base import ERPAdapter, NotFoundError

CONFIG_PATH = Path(__file__).with_name("config.yaml")


@dataclass(frozen=True)
class PolicyConfig:
    value_threshold_eur: float
    max_auto_shift_days: int
    max_delay_days: int
    inventory_tolerance_pct: float
    inventory_tolerance_units: float
    base_tier: dict[str, int]

    def within_inventory_tolerance(self, system_qty: float, counted_qty: float) -> bool:
        allowed = max(
            abs(system_qty) * self.inventory_tolerance_pct / 100, self.inventory_tolerance_units
        )
        return abs(counted_qty - system_qty) <= allowed


@lru_cache
def load_config(path: Path = CONFIG_PATH) -> PolicyConfig:
    raw = yaml.safe_load(path.read_text(encoding="utf-8"))
    return PolicyConfig(**raw)


@dataclass
class PolicyDecision:
    tier: int
    ok: bool
    reasons: list[str] = field(default_factory=list)
    value_eur: float = 0.0

    @property
    def auto_execute(self) -> bool:
        return self.ok and self.tier <= 1

    def as_dict(self) -> dict[str, Any]:
        return {
            "tier": self.tier,
            "ok": self.ok,
            "reasons": self.reasons,
            "value_eur": round(self.value_eur, 2),
            "auto_execute": self.auto_execute,
        }


WRITE_ACTIONS = {
    "update_receipt_date",
    "request_recount",
    "post_inventory_adjustment",
    "update_sales_order",
    "create_rfq",
    "split_delivery",
    "reallocate_stock",
}
# Count sheets come from the counting system in a fixed format; the SKU in the first line is
# what was counted. Free text after it (or in product notes) cannot change that.
COUNT_HEADER = re.compile(r"^\s*(?:Cycle count result for|Inventurzählung für) (SKU-\d+)\b")


def evaluate(
    proposal: ResolutionProposal,
    erp: ERPAdapter,
    config: PolicyConfig | None = None,
    *,
    event: dict | None = None,
) -> PolicyDecision:
    """`event` is the exception the proposal answers. Writes can only auto-execute when their
    target is bound to it (see `_binding`); without an event they always need a person."""
    cfg = config or load_config()
    tier = cfg.base_tier.get(proposal.action)
    if tier is None:
        return PolicyDecision(tier=2, ok=False, reasons=[f"unknown action {proposal.action!r}"])
    errors = proposal.params_errors()
    if errors:
        return PolicyDecision(tier=max(tier, 2), ok=False, reasons=errors)

    d = PolicyDecision(tier=tier, ok=True)
    try:
        _check(proposal.typed_params(), erp, cfg, d)
    except NotFoundError as exc:
        d.ok = False
        d.reasons.append(f"referenced record does not exist: {exc}")
    if d.value_eur > cfg.value_threshold_eur:
        d.tier = max(d.tier, 2)
        d.reasons.append(
            f"value EUR {d.value_eur:,.2f} is above the threshold "
            f"EUR {cfg.value_threshold_eur:,.0f}"
        )
    if d.ok and proposal.action in WRITE_ACTIONS:
        try:
            problem = _binding(proposal.typed_params(), erp, event)
        except NotFoundError as exc:
            problem = f"cannot check the link to the exception: {exc}"
        if problem:
            d.tier = max(d.tier, 2)
            d.reasons.append(f"not linked to the exception: {problem}")
    if not d.ok:
        d.tier = max(d.tier, 2)
    return d


def _same_email(a: str | None, b: str | None) -> bool:
    return bool(a and b) and a.strip().lower() == b.strip().lower()


def _binding(p: Any, erp: ERPAdapter, event: dict | None) -> str | None:
    """Ties a write's target to facts the sender cannot forge: the sender's email address
    (transport metadata) and the counted SKU from the count sheet's header. Returns the
    problem, or None if the target is bound to the exception."""
    if event is None:
        return "no exception to check against"
    payload = event.get("payload") or {}
    match p:
        case UpdateReceiptDate():
            vendor = erp.get_vendor(erp.get_purchase_order(p.purchase_order).vendor_ref)
            if not _same_email(vendor.email, payload.get("vendor_email")):
                return f"{p.purchase_order} does not belong to the vendor who sent the message"
        case UpdateSalesOrder() | SplitDelivery():
            so = erp.get_sales_order(p.sales_order)
            customer = erp.get_customer(so.customer_ref)
            if not _same_email(customer.email, payload.get("customer_email")):
                return f"{p.sales_order} does not belong to the customer who sent the message"
        case RequestRecount() | PostInventoryAdjustment():
            m = COUNT_HEADER.match(event.get("message") or "")
            if m is None:
                return "the count sheet does not name a SKU in its header"
            if m.group(1) != p.sku:
                return f"{p.sku} is not the SKU on the count sheet ({m.group(1)})"
        case _:
            pass  # create_rfq, reallocate_stock: always Tier 2 and reviewed by a person
    return None


def _violation(d: PolicyDecision, reason: str) -> None:
    d.ok = False
    d.reasons.append(reason)


def _check(p: Any, erp: ERPAdapter, cfg: PolicyConfig, d: PolicyDecision) -> None:
    match p:
        case UpdateReceiptDate():
            po = erp.get_purchase_order(p.purchase_order)
            if po.state != "purchase":
                _violation(d, f"{po.name} is not a confirmed purchase order")
            d.value_eur = sum(ln.qty * ln.price_unit for ln in po.lines)
            shift = (p.new_date - po.expected_date).days
            if shift < 0:
                d.tier = 2
                d.reasons.append(f"moves the receipt {-shift} days earlier")
            elif shift > cfg.max_auto_shift_days:
                d.tier = 2
                d.reasons.append(f"shift of {shift} days is above {cfg.max_auto_shift_days}")
        case RequestRecount():
            erp.get_product(p.sku)
        case PostInventoryAdjustment():
            product = erp.get_product(p.sku)
            on_hand = erp.get_stock_level(p.sku).on_hand
            d.value_eur = abs(p.counted_qty - on_hand) * product.unit_cost
        case UpdateSalesOrder():
            so = erp.get_sales_order(p.sales_order)
            if p.qty is not None:
                line = next((ln for ln in so.lines if ln.sku == p.sku), None)
                if line is None:
                    _violation(d, f"{so.name} has no line for {p.sku!r}")
                else:
                    d.value_eur = abs(p.qty - line.qty) * line.price_unit
            if p.qty is None and p.commitment_date is None:
                _violation(d, "nothing to change")
        case CreateRfq():
            erp.get_vendor(p.vendor_ref)
            product = erp.get_product(p.sku)
            supplier = next((s for s in product.suppliers if s.vendor_ref == p.vendor_ref), None)
            if supplier is None:
                _violation(d, f"vendor {p.vendor_ref} does not supply {p.sku}")
            else:
                d.value_eur = p.qty * supplier.price
        case SplitDelivery():
            so = erp.get_sales_order(p.sales_order)
            line = next((ln for ln in so.lines if ln.sku == p.sku), None)
            if line is None:
                _violation(d, f"{so.name} has no line for {p.sku!r}")
            else:
                d.value_eur = (p.qty_now + p.qty_later) * line.price_unit
        case ReallocateStock():
            for name in (p.from_sales_order, p.to_sales_order):
                so = erp.get_sales_order(name)
                if all(ln.sku != p.sku for ln in so.lines):
                    _violation(d, f"{name} has no line for {p.sku!r}")
            d.value_eur = p.qty * erp.get_product(p.sku).sale_price
        case DraftCustomerNotice():
            for name in p.sales_orders:
                erp.get_sales_order(name)
        case DraftDecline():
            erp.get_sales_order(p.sales_order)
