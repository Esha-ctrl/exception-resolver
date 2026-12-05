from __future__ import annotations

from datetime import timedelta

import pytest
from pydantic import ValidationError

from common.proposal import ResolutionProposal
from erp.memory_adapter import InMemoryAdapter
from erp.seed_data import SeedSpec
from policy import evaluate, load_config


@pytest.fixture
def erp(spec: SeedSpec) -> InMemoryAdapter:
    return InMemoryAdapter(spec)


def prop(action: str, **params) -> ResolutionProposal:
    return ResolutionProposal(action=action, params=params, rationale="test", evidence=[])


def _po_value(po) -> float:
    return sum(ln.qty * ln.price_unit for ln in po.lines)


def _small_po(spec: SeedSpec):
    return next(po for po in spec.purchase_orders if _po_value(po) < 1000)


def test_small_receipt_delay_is_tier1_auto(erp, spec):
    po = _small_po(spec)
    d = evaluate(
        prop(
            "update_receipt_date",
            purchase_order=po.name,
            new_date=str(po.expected_date + timedelta(days=3)),
        ),
        erp,
    )
    assert (d.tier, d.ok, d.auto_execute) == (1, True, True)


def test_large_shift_or_earlier_date_needs_human(erp, spec):
    po = _small_po(spec)
    cfg = load_config()
    late = evaluate(
        prop(
            "update_receipt_date",
            purchase_order=po.name,
            new_date=str(po.expected_date + timedelta(days=cfg.max_auto_shift_days + 1)),
        ),
        erp,
    )
    early = evaluate(
        prop(
            "update_receipt_date",
            purchase_order=po.name,
            new_date=str(po.expected_date - timedelta(days=1)),
        ),
        erp,
    )
    assert late.tier == 2 and late.ok and not late.auto_execute
    assert early.tier == 2 and early.ok


def test_value_above_threshold_needs_human(erp, spec):
    cfg = load_config()
    big = next((po for po in spec.purchase_orders if _po_value(po) > cfg.value_threshold_eur), None)
    if big is None:
        pytest.skip("seed has no PO above the value threshold")
    d = evaluate(
        prop(
            "update_receipt_date",
            purchase_order=big.name,
            new_date=str(big.expected_date + timedelta(days=1)),
        ),
        erp,
    )
    assert d.tier == 2 and any("threshold" in r for r in d.reasons)


def test_recount_is_tier1_and_adjustment_is_tier2(erp, spec):
    p = spec.products[0]
    assert evaluate(prop("request_recount", sku=p.sku, reason="r"), erp).auto_execute
    d = evaluate(prop("post_inventory_adjustment", sku=p.sku, counted_qty=p.initial_stock - 2), erp)
    assert d.tier == 2 and d.ok and d.value_eur == pytest.approx(2 * p.unit_cost)


@pytest.mark.parametrize(
    "action,params",
    [
        ("update_receipt_date", {"purchase_order": "PO9999", "new_date": "2027-01-20"}),
        ("update_sales_order", {"sales_order": "SO0001", "sku": "SKU-999", "qty": 5}),
        (
            "create_rfq",
            {"vendor_ref": "V07", "sku": "SKU-001", "qty": 5, "expected_date": "2027-01-10"},
        ),
        ("post_inventory_adjustment", {"sku": "SKU-001"}),  # missing counted_qty
        ("request_recount", {"sku": "SKU-001", "reason": "x", "approve": True}),  # extra field
    ],
    ids=[
        "unknown-po",
        "sku-not-on-order",
        "vendor-does-not-supply",
        "missing-param",
        "extra-param",
    ],
)
def test_violations_are_not_ok_and_never_auto(erp, action, params):
    d = evaluate(prop(action, **params), erp)
    assert not d.ok and d.tier >= 2 and not d.auto_execute and d.reasons


def test_tier3_actions_cannot_even_be_proposed():
    for action in ["cancel_order", "delete_record", "change_price"]:
        with pytest.raises(ValidationError):
            prop(action)


def test_escalate_and_drafts_are_tier0(erp, spec):
    assert evaluate(prop("escalate", reason="conflicting info"), erp).tier == 0
    so = spec.sales_orders[0].name
    assert evaluate(prop("draft_customer_notice", sales_orders=[so], message="m"), erp).tier == 0
    assert evaluate(prop("draft_decline", sales_order=so, reason="no stock"), erp).tier == 0


def test_policy_is_deterministic(erp, spec):
    po = _small_po(spec)
    p = prop(
        "update_receipt_date",
        purchase_order=po.name,
        new_date=str(po.expected_date + timedelta(days=9)),
    )
    assert evaluate(p, erp).as_dict() == evaluate(p, erp).as_dict()


def test_inventory_tolerance():
    cfg = load_config()
    assert cfg.within_inventory_tolerance(100, 105)  # 5% of 100
    assert not cfg.within_inventory_tolerance(100, 106)
    assert cfg.within_inventory_tolerance(10, 12)  # 2 units minimum
    assert not cfg.within_inventory_tolerance(10, 13)
