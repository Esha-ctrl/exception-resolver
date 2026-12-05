"""Stock projection over time for one SKU, from ERP reads only.

Used by the label rules. Events are processed by date; on the same day receipts come before
deliveries. "Short" means the running balance goes below zero after that order's demand.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date

from erp.base import ERPAdapter


@dataclass(frozen=True)
class Demand:
    sales_order: str
    when: date
    qty: float


@dataclass(frozen=True)
class Supply:
    purchase_order: str
    when: date
    qty: float


def supply_and_demand(erp: ERPAdapter, sku: str) -> tuple[float, list[Supply], list[Demand]]:
    on_hand = erp.get_stock_level(sku).on_hand
    supply = []
    for r in erp.list_receipts():
        for ln in r.lines:
            if ln.sku == sku:
                supply.append(Supply(r.purchase_order, r.scheduled_date, ln.qty))
    demand = []
    for so in erp.list_sales_orders(sku=sku):
        for ln in so.lines:
            if ln.sku == sku:
                demand.append(Demand(so.name, so.commitment_date, ln.qty - ln.qty_delivered))
    return on_hand, supply, demand


def short_orders(on_hand: float, supply: list[Supply], demand: list[Demand]) -> set[str]:
    """Sales orders that cannot be fully served on their commitment date."""
    events = [(s.when, 0, s.qty, None) for s in supply]
    events += [(d.when, 1, -d.qty, d.sales_order) for d in demand]
    balance, short = on_hand, set()
    for _when, _order, qty, so in sorted(events, key=lambda e: (e[0], e[1], e[3] or "")):
        balance += qty
        if so is not None and balance < 0:
            short.add(so)
    return short


def available_on(on_hand: float, supply: list[Supply], demand: list[Demand], when: date) -> float:
    """Stock left on `when` after all receipts and demand dated on or before it."""
    return (
        on_hand
        + sum(s.qty for s in supply if s.when <= when)
        - sum(d.qty for d in demand if d.when <= when)
    )
