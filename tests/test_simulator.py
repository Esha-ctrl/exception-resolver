from __future__ import annotations

from collections import Counter

import pytest

from common.proposal import ResolutionProposal
from erp.memory_adapter import InMemoryAdapter
from policy import evaluate
from simulator.scenarios import generate


@pytest.fixture(scope="module")
def scenarios():
    return generate(InMemoryAdapter(), 200, seed=1)


def test_deterministic(scenarios):
    again = generate(InMemoryAdapter(), 200, seed=1)
    assert [(s.case_id, s.message, s.label) for s in again] == [
        (s.case_id, s.message, s.label) for s in scenarios
    ]
    assert generate(InMemoryAdapter(), 20, seed=2)[0].message != scenarios[0].message


def test_mix_roughly_matches_brief(scenarios):
    types = Counter(s.type for s in scenarios)
    assert set(types) == {"late_shipment", "stock_mismatch", "order_change"}
    assert all(40 <= n <= 90 for n in types.values()), types
    share = sum(s.label["escalate"] for s in scenarios) / len(scenarios)
    assert 0.12 <= share <= 0.30, share
    assert {s.noise["lang"] for s in scenarios} == {"en", "de"}


def test_every_resolution_type_appears(scenarios):
    by_type = {
        t: {s.label["action"] for s in scenarios if s.type == t}
        for t in ("late_shipment", "stock_mismatch", "order_change")
    }
    assert by_type["late_shipment"] >= {
        "update_receipt_date",
        "create_rfq",
        "draft_customer_notice",
        "escalate",
    }
    assert by_type["stock_mismatch"] >= {"post_inventory_adjustment", "request_recount", "escalate"}
    assert by_type["order_change"] >= {
        "update_sales_order",
        "split_delivery",
        "draft_decline",
        "escalate",
    }


def test_labels_never_violate_policy(scenarios):
    erp = InMemoryAdapter()
    for s in scenarios:
        params = s.label["params"] or {"reason": "label"}
        p = ResolutionProposal(action=s.label["action"], params=params, rationale="label")
        d = evaluate(p, erp)
        assert d.ok, (s.case_id, s.label, d.reasons)


def test_graded_params_exist_in_label(scenarios):
    for s in scenarios:
        assert set(s.label["graded"]) <= set(s.label["params"]), s.label


def test_label_is_not_in_the_event(scenarios):
    for s in scenarios:
        assert "label" not in s.payload and "rule" not in s.payload


@pytest.mark.odoo
def test_same_labels_on_odoo_and_memory(odoo_adapter):
    odoo = generate(odoo_adapter, 30, seed=7)
    mem = generate(InMemoryAdapter(), 30, seed=7)
    assert [(s.message, s.label) for s in odoo] == [(s.message, s.label) for s in mem]
