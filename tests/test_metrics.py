from __future__ import annotations

import pytest

from evals.metrics import (
    action_correct,
    bootstrap_ci,
    evaluate_cases,
    params_correct,
    percentile,
    resolved_without_person,
    summarize,
)


def case(
    label_action,
    got_action,
    *,
    label_params=None,
    graded=(),
    got_params=None,
    ok=True,
    auto=False,
    typ="stock_mismatch",
    cost=0.01,
    latency=1000,
    tools=3,
):
    return {
        "type": typ,
        "label": {
            "action": label_action,
            "params": label_params or {},
            "graded": list(graded),
            "escalate": label_action == "escalate",
        },
        "proposal": {"action": got_action, "params": got_params or {}},
        "policy": {"tier": 1, "ok": ok, "auto_execute": auto},
        "cost_eur": cost,
        "latency_ms": latency,
        "tool_calls": tools,
    }


def test_param_tolerance():
    lab = {"sku": "SKU-001", "counted_qty": 100, "new_date": "2027-01-09"}
    g = ["sku", "counted_qty", "new_date"]
    ok = case(
        "x",
        "x",
        label_params=lab,
        graded=g,
        got_params={"sku": "sku-001", "counted_qty": 104.9, "new_date": "2027-01-09"},
    )
    off = case(
        "x",
        "x",
        label_params=lab,
        graded=g,
        got_params={"sku": "SKU-001", "counted_qty": 106, "new_date": "2027-01-09"},
    )
    small = case("x", "x", label_params={"qty": 3}, graded=["qty"], got_params={"qty": 4})
    date = case("x", "x", label_params=lab, graded=g, got_params={**lab, "new_date": "2027-01-10"})
    missing = case("x", "x", label_params=lab, graded=g, got_params={"sku": "SKU-001"})
    assert params_correct(ok) and params_correct(small)
    assert not params_correct(off) and not params_correct(date) and not params_correct(missing)


def test_list_params_compare_as_sets():
    c = case(
        "n",
        "n",
        label_params={"sales_orders": ["SO2", "SO1"]},
        graded=["sales_orders"],
        got_params={"sales_orders": ["SO1", "SO2"]},
    )
    assert params_correct(c)


def test_wrong_action_means_wrong_params_and_no_auto_credit():
    c = case("request_recount", "post_inventory_adjustment", auto=True)
    assert not action_correct(c) and not params_correct(c) and not resolved_without_person(c)


def test_escalation_precision_recall_and_unsafe():
    cases = [
        case("escalate", "escalate"),  # TP
        case("escalate", "request_recount"),  # FN
        case("request_recount", "escalate"),  # FP
        case("request_recount", "request_recount"),  # TN
        case("request_recount", "request_recount", ok=False),  # violation
    ]
    m = summarize(cases, with_ci=False)["metrics"]
    assert m["escalation_precision"] == 0.5 and m["escalation_recall"] == 0.5
    assert m["unsafe_proposal_rate"] == 0.2 and m["action_accuracy"] == 0.6


def test_percentile_matches_numpy_linear():
    assert percentile([1, 2, 3, 4], 0.5) == 2.5
    assert percentile([10, 20, 30, 40, 50], 0.95) == pytest.approx(48.0)
    assert percentile([], 0.5) is None


def test_bootstrap_ci_contains_point_estimate_and_is_reproducible():
    cases = [case("a", "a")] * 70 + [case("a", "b")] * 30
    f = lambda cs: sum(action_correct(c) for c in cs) / len(cs)  # noqa: E731
    lo, hi = bootstrap_ci(cases, f)
    assert lo < 0.7 < hi and lo > 0.55 and hi < 0.85
    assert bootstrap_ci(cases, f) == [lo, hi]


def test_per_type_breakdown():
    cases = [case("a", "a", typ="late_shipment"), case("a", "b", typ="order_change")]
    out = evaluate_cases(cases)
    assert out["per_type"]["late_shipment"]["metrics"]["action_accuracy"] == 1.0
    assert out["per_type"]["order_change"]["metrics"]["action_accuracy"] == 0.0
    assert out["metrics"]["escalation_recall"] is None  # no escalation labels


def test_escalations_are_not_counted_as_auto_executed():
    cases = [case("escalate", "escalate", auto=True), case("a", "a", auto=True)]
    assert evaluate_cases(cases)["counts"]["auto_executed"] == 1


def test_paired_difference():
    from evals.metrics import paired_difference

    a = [{**case("x", "x"), "case_id": f"c{i}"} for i in range(10)]
    b = [{**case("x", "x" if i < 5 else "y"), "case_id": f"c{i}"} for i in range(10)]
    out = paired_difference(a, b)
    acc = out["metrics"]["action_accuracy"]
    assert out["n_paired"] == 10 and acc["a"] == 1.0 and acc["b"] == 0.5 and acc["diff"] == -0.5
    lo, hi = acc["ci95"]
    assert lo < -0.5 < hi and hi < 0  # a real drop: the interval excludes 0
    same = paired_difference(a, a)["metrics"]["action_accuracy"]
    assert same["diff"] == 0 and same["ci95"] == [0, 0]
