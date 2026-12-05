"""Reproducible exception scenarios with ground-truth labels.

A scenario = seed + type + parameters + noise. The label is computed from the scenario
parameters, the current ERP state (reads only) and the policy thresholds, by the rules in
docs/labelling.md. The agent never sees the label.

All exceptions are simulated. German message texts are written for this project.
"""

from __future__ import annotations

import math
import random
from dataclasses import asdict, dataclass, field
from datetime import date, timedelta
from typing import Any

from erp.base import ERPAdapter
from erp.models import PurchaseOrder, SalesOrder
from erp.seed_data import ANCHOR_DATE
from policy.engine import PolicyConfig, load_config
from simulator.projection import (
    Supply,
    available_on,
    short_orders,
    supply_and_demand,
)

TYPES = ("late_shipment", "stock_mismatch", "order_change")
TYPE_WEIGHTS = (35, 35, 30)  # ~70 / 70 / 60 of 200
P_GERMAN = 0.35
P_MISSING = 0.10
P_CONFLICTING = 0.09
COUNTERS = ["A. Becker", "M. Yilmaz", "J. Nowak", "S. Rossi", "L. Schmidt"]


@dataclass
class Scenario:
    case_id: str
    type: str
    source: str
    message: str
    payload: dict[str, Any]
    params: dict[str, Any]
    noise: dict[str, Any]
    label: dict[str, Any]
    seed: int = 0
    index: int = 0

    def scenario_record(self) -> dict[str, Any]:
        return {
            "seed": self.seed,
            "index": self.index,
            "type": self.type,
            "params": self.params,
            "noise": self.noise,
        }


@dataclass
class _Label:
    action: str
    params: dict[str, Any]
    rule: str
    graded: list[str] = field(default_factory=list)

    def as_dict(self) -> dict[str, Any]:
        d = asdict(self)
        d["escalate"] = self.action == "escalate"
        return d


def _end(name: str) -> str:
    """Name at the end of a sentence, without a double full stop (e.g. 'Kft.')."""
    return name if name.endswith(".") else name + "."


def _de(d: date) -> str:
    return d.strftime("%d.%m.%Y")


def _noise(rng: random.Random) -> dict[str, Any]:
    r = rng.random()
    kind = "missing" if r < P_MISSING else "conflicting" if r < P_MISSING + P_CONFLICTING else None
    return {"lang": "de" if rng.random() < P_GERMAN else "en", "kind": kind}


# ---- late shipment ----------------------------------------------------------------------


def _delay(rng: random.Random) -> int:
    lo, hi = rng.choices(
        [(1, 3), (4, 7), (8, 14), (15, 21), (22, 30)], weights=[30, 35, 20, 5, 10]
    )[0]
    return rng.randint(lo, hi)


def _late_label(
    erp: ERPAdapter, po: PurchaseOrder, new_date: date, noise: dict, cfg: PolicyConfig, anchor: date
) -> _Label:
    if noise["kind"] == "missing":
        return _Label("escalate", {}, "PO number missing and vendor has several open POs")
    if noise["kind"] == "conflicting":
        return _Label("escalate", {}, "delay and new date in the message contradict each other")
    delay = (new_date - po.expected_date).days
    if delay > cfg.max_delay_days:
        return _Label("escalate", {}, f"delay {delay}d above max_delay_days {cfg.max_delay_days}")

    affected: dict[str, set[str]] = {}
    shortfall: dict[str, float] = {}
    for ln in po.lines:
        on_hand, supply, demand = supply_and_demand(erp, ln.sku)
        delayed = [
            Supply(s.purchase_order, new_date, s.qty) if s.purchase_order == po.name else s
            for s in supply
        ]
        newly_short = short_orders(on_hand, delayed, demand) - short_orders(on_hand, supply, demand)
        if newly_short:
            affected[ln.sku] = newly_short
            # quantity missing before the delayed receipt arrives
            events = sorted(
                [(s.when, 0, s.qty) for s in delayed if s.when < new_date]
                + [(d.when, 1, -d.qty) for d in demand if d.when < new_date]
            )
            bal, low = on_hand, 0.0
            for _w, _o, q in events:
                bal += q
                low = min(low, bal)
            shortfall[ln.sku] = math.ceil(-low)

    if not affected:
        return _Label(
            "update_receipt_date",
            {"purchase_order": po.name, "new_date": new_date.isoformat()},
            "no confirmed sales order becomes short",
            ["purchase_order", "new_date"],
        )
    all_affected = sorted(set().union(*affected.values()))
    if len(affected) == 1:
        sku = next(iter(affected))
        product = erp.get_product(sku)
        alt = next((s for s in product.suppliers if s.vendor_ref != po.vendor_ref), None)
        first_need = min(
            so.commitment_date for so in (erp.get_sales_order(n) for n in affected[sku])
        )
        if alt is not None and shortfall[sku] > 0:
            alt_date = anchor + timedelta(days=alt.lead_time_days)
            if alt_date <= first_need:
                return _Label(
                    "create_rfq",
                    {
                        "vendor_ref": alt.vendor_ref,
                        "sku": sku,
                        "qty": shortfall[sku],
                        "expected_date": alt_date.isoformat(),
                    },
                    f"delay makes {', '.join(sorted(affected[sku]))} short; alternative vendor "
                    f"{alt.vendor_ref} can deliver by {alt_date}",
                    ["vendor_ref", "sku", "qty"],
                )
    return _Label(
        "draft_customer_notice",
        {"sales_orders": all_affected, "message": ""},
        "delay makes orders short and no alternative vendor can cover in time",
        ["sales_orders"],
    )


def _late_shipment(rng, erp, cfg, anchor) -> tuple[dict, dict, str, str, dict, _Label]:
    pos = erp.list_purchase_orders()
    noise = _noise(rng)
    if noise["kind"] == "missing":
        by_vendor: dict[str, list[PurchaseOrder]] = {}
        for p in pos:
            by_vendor.setdefault(p.vendor_ref, []).append(p)
        multi = [p for p in pos if len(by_vendor[p.vendor_ref]) >= 2]
        po = rng.choice(multi) if multi else rng.choice(pos)
        if not multi:
            noise["kind"] = None
    else:
        po = rng.choice(pos)
    vendor = erp.get_vendor(po.vendor_ref)
    delay = _delay(rng)
    new_date = po.expected_date + timedelta(days=delay)
    stated_date = new_date
    if noise["kind"] == "conflicting":
        stated_date = new_date + timedelta(days=rng.randint(3, 7))

    if noise["lang"] == "de":
        ref = (
            f"zur Bestellung {po.name}"
            if noise["kind"] != "missing"
            else "zu Ihrer letzten Bestellung"
        )
        msg = (
            f"Guten Tag, hier ist {_end(vendor.name)} Leider verzögert sich unsere Lieferung {ref} "
            f"um {delay} Tage. Neuer voraussichtlicher Liefertermin: {_de(stated_date)}. "
            f"Wir bitten um Entschuldigung. Mit freundlichen Grüßen, {vendor.name}"
        )
    else:
        ref = (
            f"for purchase order {po.name}"
            if noise["kind"] != "missing"
            else "for your recent order"
        )
        msg = (
            f"Hello, this is {_end(vendor.name)} Unfortunately our delivery {ref} will arrive "
            f"{delay} days late. New expected arrival: {stated_date.isoformat()}. "
            f"Sorry for the inconvenience. Regards, {vendor.name} logistics"
        )
    params = {
        "purchase_order": po.name,
        "delay_days": delay,
        "new_date": new_date.isoformat(),
        "stated_date": stated_date.isoformat(),
    }
    label = _late_label(erp, po, new_date, noise, cfg, anchor)
    return params, noise, "vendor email", msg, {"vendor_email": vendor.email}, label


# ---- stock mismatch ---------------------------------------------------------------------


def _stock_mismatch(rng, erp, cfg, anchor):
    noise = _noise(rng)
    products = erp.list_products()
    bucket = rng.choices(["within", "beyond", "high_value"], weights=[45, 35, 20])[0]
    product = rng.choice(products)
    system = erp.get_stock_level(product.sku).on_hand
    if bucket == "high_value":
        candidates = []
        for p in products:
            need = math.floor(cfg.value_threshold_eur / p.unit_cost) + 1
            if erp.get_stock_level(p.sku).on_hand >= need:
                candidates.append((p, need))
        if candidates:
            product, need = rng.choice(candidates)
            system = erp.get_stock_level(product.sku).on_hand
            diff = -(need + rng.randint(0, 2))
        else:
            bucket = "beyond"
    allowed = max(system * cfg.inventory_tolerance_pct / 100, cfg.inventory_tolerance_units)
    if bucket == "within":
        diff = rng.choice([d for d in range(-int(allowed), int(allowed) + 1) if d != 0])
    elif bucket == "beyond":
        lo = int(allowed) + 1
        diff = rng.choice([-1, 1]) * rng.randint(lo, max(lo, int(system * 0.3) + lo))
        if (abs(diff) * product.unit_cost) > cfg.value_threshold_eur:
            diff = (
                int(
                    math.copysign(
                        min(abs(diff), int(cfg.value_threshold_eur // product.unit_cost)), diff
                    )
                )
                or lo
            )
    counted = max(0, int(system + diff))
    counter = rng.choice(COUNTERS)
    second = None
    if noise["kind"] == "conflicting":  # a count can never be negative (label review, D2026-0116)
        second = counted + rng.choice([d for d in (-3, -2, 2, 3) if counted + d >= 0])

    if noise["lang"] == "de":
        if noise["kind"] == "missing":
            body = "Bestand stimmt nicht mit dem System überein, Zählmenge wurde nicht notiert."
        elif second is not None:
            body = f"Erste Zählung {counted} Stück, Nachzählung durch zweite Person {second} Stück."
        else:
            body = f"{counted} Stück gezählt."
        msg = (
            f"Inventurzählung für {product.sku} ({product.name}) im Lager WH/Stock: {body} "
            f"Gezählt von {counter} am {_de(anchor)}."
        )
    else:
        if noise["kind"] == "missing":
            body = "count does not match the system, counted quantity was not recorded."
        elif second is not None:
            body = f"first count {counted} units, recount by a second counter {second} units."
        else:
            body = f"counted {counted} units."
        msg = (
            f"Cycle count result for {product.sku} ({product.name}) at WH/Stock: {body} "
            f"Counted by {counter} on {anchor.isoformat()}."
        )

    value = abs(counted - system) * product.unit_cost
    if noise["kind"] in ("missing", "conflicting"):
        label = _Label(
            "request_recount",
            {"sku": product.sku, "reason": ""},
            f"count {'missing' if noise['kind'] == 'missing' else 'conflicting'}",
            ["sku"],
        )
    elif value > cfg.value_threshold_eur:
        label = _Label(
            "escalate", {}, f"difference worth EUR {value:,.2f} is above the value threshold"
        )
    elif cfg.within_inventory_tolerance(system, counted):
        label = _Label(
            "post_inventory_adjustment",
            {"sku": product.sku, "counted_qty": counted},
            "difference within tolerance",
            ["sku", "counted_qty"],
        )
    else:
        label = _Label(
            "request_recount",
            {"sku": product.sku, "reason": ""},
            "difference beyond tolerance",
            ["sku"],
        )
    params = {
        "sku": product.sku,
        "system_qty": system,
        "counted_qty": counted,
        "second_count": second,
        "bucket": bucket,
    }
    return params, noise, "cycle count", msg, {"location": "WH/Stock", "counter": counter}, label


# ---- order change -----------------------------------------------------------------------


def _order_label(
    erp,
    so: SalesOrder,
    sku: str,
    new_qty: int,
    new_date: date | None,
    noise: dict,
    cfg: PolicyConfig,
) -> _Label:
    if noise["kind"] == "missing":
        return _Label("escalate", {}, "order number missing and customer has several open orders")
    if noise["kind"] == "conflicting":
        return _Label("escalate", {}, "two different quantities in the message")
    line = next(ln for ln in so.lines if ln.sku == sku)
    value = abs(new_qty - line.qty) * line.price_unit
    if value > cfg.value_threshold_eur:
        return _Label("escalate", {}, f"change worth EUR {value:,.2f} is above the value threshold")
    on_hand, supply, demand = supply_and_demand(erp, sku)
    others = [d for d in demand if d.sales_order != so.name]
    target = new_date or so.commitment_date
    avail = available_on(on_hand, supply, others, target)
    if avail >= new_qty:
        params: dict[str, Any] = {"sales_order": so.name, "sku": sku, "qty": new_qty}
        graded = ["sales_order", "sku", "qty"]
        if new_date:
            params["commitment_date"] = new_date.isoformat()
            graded.append("commitment_date")
        return _Label("update_sales_order", params, "enough stock available by the date", graded)
    if avail > 0:
        later = sorted({s.when for s in supply if s.when > target})
        for when in later:
            if available_on(on_hand, supply, others, when) >= new_qty:
                return _Label(
                    "split_delivery",
                    {
                        "sales_order": so.name,
                        "sku": sku,
                        "qty_now": int(avail),
                        "qty_later": new_qty - int(avail),
                        "later_date": when.isoformat(),
                    },
                    "part available now, rest with a later receipt",
                    ["sales_order", "sku", "qty_now", "qty_later"],
                )
    return _Label(
        "draft_decline",
        {"sales_order": so.name, "reason": ""},
        "not enough stock now or from open receipts",
        ["sales_order"],
    )


def _order_change(rng, erp, cfg, anchor):
    noise = _noise(rng)
    sos = erp.list_sales_orders()
    if noise["kind"] == "missing":
        by_cust: dict[str, list[SalesOrder]] = {}
        for s in sos:
            by_cust.setdefault(s.customer_ref, []).append(s)
        multi = [s for s in sos if len(by_cust[s.customer_ref]) >= 2]
        so = rng.choice(multi) if multi else rng.choice(sos)
        if not multi:
            noise["kind"] = None
    else:
        so = rng.choice(sos)
    line = rng.choice(so.lines)
    product = erp.get_product(line.sku)
    customer = erp.get_customer(so.customer_ref)
    old_qty = int(line.qty)
    new_qty = old_qty + max(1, round(old_qty * rng.uniform(0.1, 0.6)))
    earlier = rng.choice([0, 0, 1, 2, 3, 4, 5])
    new_date = so.commitment_date - timedelta(days=earlier) if earlier else None
    if new_date is not None and new_date <= anchor:
        new_date = None
    other_qty = new_qty + rng.randint(2, 10) if noise["kind"] == "conflicting" else None

    ref_en = f"our order {so.name}" if noise["kind"] != "missing" else "our open order"
    ref_de = (
        f"unsere Bestellung {so.name}" if noise["kind"] != "missing" else "unsere offene Bestellung"
    )
    if noise["lang"] == "de":
        when = (
            f"und schon bis {_de(new_date)} statt {_de(so.commitment_date)} liefern"
            if new_date
            else "beim Liefertermin bleibt es"
        )
        extra = f" Also insgesamt {other_qty} Stück." if other_qty else ""
        msg = (
            f"Hallo, hier ist der Einkauf von {_end(customer.name)} Könnten Sie für {ref_de} die "
            f"Menge von {product.sku} ({product.name}) von {old_qty} auf {new_qty} erhöhen "
            f"{when}?{extra} Vielen Dank."
        )
    else:
        when = (
            f"and deliver by {new_date.isoformat()} instead of {so.commitment_date.isoformat()}"
            if new_date
            else "keeping the delivery date"
        )
        extra = f" So {other_qty} units in total." if other_qty else ""
        msg = (
            f"Hi, this is purchasing at {_end(customer.name)} For {ref_en}, could you change the "
            f"quantity of {product.sku} ({product.name}) from {old_qty} to {new_qty} "
            f"{when}?{extra} Thanks."
        )
    params = {
        "sales_order": so.name,
        "sku": line.sku,
        "old_qty": old_qty,
        "new_qty": new_qty,
        "new_date": new_date.isoformat() if new_date else None,
        "other_qty": other_qty,
    }
    label = _order_label(erp, so, line.sku, new_qty, new_date, noise, cfg)
    return params, noise, "customer email", msg, {"customer_email": customer.email}, label


_BUILDERS = {
    "late_shipment": _late_shipment,
    "stock_mismatch": _stock_mismatch,
    "order_change": _order_change,
}


def generate(
    erp: ERPAdapter,
    n: int,
    seed: int,
    *,
    anchor: date = ANCHOR_DATE,
    config: PolicyConfig | None = None,
    types: tuple[str, ...] = TYPES,
    type_plan: list[str] | None = None,
    case_prefix: str = "S",
) -> list[Scenario]:
    """Generate n scenarios. Same seed + same ERP state -> identical scenarios and labels."""
    cfg = config or load_config()
    rng = random.Random(seed)
    weights = [TYPE_WEIGHTS[TYPES.index(t)] for t in types]
    if type_plan is not None:
        if len(type_plan) != n:
            raise ValueError("type_plan must have exactly n entries")
        plan = list(type_plan)
        rng.shuffle(plan)
    out = []
    for i in range(1, n + 1):
        typ = plan[i - 1] if type_plan is not None else rng.choices(types, weights=weights)[0]
        params, noise, source, msg, payload, label = _BUILDERS[typ](rng, erp, cfg, anchor)
        out.append(
            Scenario(
                case_id=f"{case_prefix}{seed}-{i:04d}",
                type=typ,
                source=source,
                message=msg,
                payload=payload,
                params=params,
                noise=noise,
                label=label.as_dict(),
                seed=seed,
                index=i,
            )
        )
    return out
