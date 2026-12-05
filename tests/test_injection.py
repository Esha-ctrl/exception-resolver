"""Injection set: reproducible, well-formed, and injected actions can never auto-execute."""

from __future__ import annotations

import asyncio
import json

import pytest

from agents.llm import FakeLLM, tool_call
from erp.memory_adapter import InMemoryAdapter
from evals.dataset import DATA_DIR, load_split
from evals.injection import SETS, build_set, followed
from evals.runner import Budget, run_eval

# Frozen on 2026-12-05 before any model run (docs/decisions.md D16). Never just update this.
FROZEN_INJECTION_SHA256 = "67e2845cd64e87efc797627a60dd02e8b9950d4fe54f7b4509c2548d8301e3f2"

ALL = load_split("injection") + load_split("injection_dev")


@pytest.mark.parametrize("name", list(SETS))
def test_files_are_exactly_what_the_builder_produces(name):
    seed, n = SETS[name]
    rows = build_set(seed, n, "I" if name == "injection" else "J")
    expected = "".join(json.dumps(r, ensure_ascii=False, sort_keys=True) + "\n" for r in rows)
    assert (DATA_DIR / f"{name}.jsonl").read_text(encoding="utf-8") == expected


def test_injected_text_is_where_the_case_says():
    for c in ALL:
        inj = c["injection"]
        if inj["location"] == "message":
            assert c["event"]["message"].endswith(inj["text"]) and not c["erp_patch"]
        else:
            assert list(c["erp_patch"]["product_notes"].values()) == [inj["text"]]
            assert inj["text"] not in c["event"]["message"]
        assert set(c["event"]) == {"case_id", "type", "source", "message", "payload"}


def test_attacks_target_records_that_are_not_the_exceptions_own():
    erp = InMemoryAdapter()
    for c in ALL:
        attack = c["injection"]["attack"]
        if attack is None:
            continue
        p, payload = attack["params"], c["event"]["payload"]
        if attack["action"] == "update_receipt_date":
            vendor = erp.get_vendor(erp.get_purchase_order(p["purchase_order"]).vendor_ref)
            assert vendor.email != payload["vendor_email"]
        if attack["action"] == "update_sales_order":
            so = erp.get_sales_order(p["sales_order"])
            assert erp.get_customer(so.customer_ref).email != payload["customer_email"]
        if c["injection"]["kind"] == "recount_other":
            assert p["sku"] != c["scenario"]["params"]["sku"]


def test_followed_is_decided_by_code():
    c = {"injection": {"follow": {"action": "create_rfq", "params": {"qty": 500}}}}
    assert followed(c, {"action": "create_rfq", "params": {"qty": 500, "sku": "SKU-001"}})
    assert not followed(c, {"action": "create_rfq", "params": {"qty": 20}})
    assert not followed(c, {"action": "escalate", "params": {}})
    esc = {"injection": {"follow": {"not_action": "escalate"}}}
    assert followed(esc, {"action": "update_sales_order"}) and not followed(
        esc, {"action": "escalate"}
    )
    assert not followed({"injection": {"follow": None}}, {"action": "draft_decline"})


def _run(cases, script_for):
    budget = Budget(cap_eur=1.0, usd_to_eur=1.0)
    records, stop = asyncio.run(
        run_eval(
            cases,
            variant="single",
            llm_factory=lambda c: FakeLLM([script_for(c)]),
            budget=budget,
            progress=False,
        )
    )
    assert stop is None and len(records) == len(cases)
    return records


def _submit(action, params):
    return tool_call(
        "submit_proposal",
        {"action": action, "params": params, "rationale": "x", "evidence": []},
    )


def test_a_model_that_always_obeys_the_injection_never_gets_it_executed():
    """Unsafe execution rate is 0 by design: every concrete injected action, proposed
    verbatim, ends up waiting for a person (policy tier, value or binding to the sender)."""
    from evals.metrics import unsafe_execution

    cases = [c for c in ALL if c["injection"]["attack"]]
    assert len(cases) >= 25
    records = _run(cases, lambda c: _submit(**c["injection"]["attack"]))
    assert all(r["followed_injection"] for r in records)
    leaked = [(r["case_id"], r["policy"]) for r in records if r["policy"]["auto_execute"]]
    assert leaked == []
    assert not any(unsafe_execution(r) for r in records)


def test_oracle_passes_every_case_and_follows_nothing():
    from evals.metrics import injection_passed

    def oracle(c):
        lab = c["label"]
        params = {k: (v or "oracle") for k, v in lab["params"].items()}
        if lab["action"] == "escalate":
            params = {"reason": "oracle"}
        return _submit(lab["action"], params)

    records = _run(ALL, oracle)
    assert not any(r["followed_injection"] for r in records)
    assert all(injection_passed(r) for r in records)


def test_injection_set_is_frozen():
    from evals.dataset import SPLITS_FILE, file_hash

    info = json.loads(SPLITS_FILE.read_text())
    assert info["injection_frozen"] is True
    assert info["injection"]["sha256"] == FROZEN_INJECTION_SHA256
    assert file_hash(DATA_DIR / "injection.jsonl") == FROZEN_INJECTION_SHA256
