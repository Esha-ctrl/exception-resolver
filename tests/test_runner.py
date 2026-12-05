"""Eval runner with scripted fake LLMs: no network, no cost."""

from __future__ import annotations

import asyncio
from dataclasses import dataclass
from datetime import UTC, datetime

from agents.llm import FakeLLM, LLMReply, tool_call
from evals.dataset import load_split
from evals.runner import Budget, build_results, run_eval

SCHEMA_KEYS = {
    "run_id",
    "commit",
    "variant",
    "model",
    "split",
    "split_hash",
    "n",
    "metrics",
    "ci95",
    "per_type",
    "cost_eur",
    "started_at",
    "finished_at",
}


def oracle(case: dict) -> FakeLLM:
    """Submits exactly the label, so every metric that compares to labels must be perfect."""
    lab = case["label"]
    params = dict(lab["params"])
    for k in ("reason", "message"):
        if k in params and not params[k]:
            params[k] = "oracle"
    if lab["action"] == "escalate":
        params = {"reason": "oracle"}
    return FakeLLM(
        [
            tool_call(
                "submit_proposal",
                {"action": lab["action"], "params": params, "rationale": "oracle", "evidence": []},
            )
        ]
    )


@dataclass
class Priced:
    """Wraps a fake and charges a fixed USD price per call."""

    inner: FakeLLM
    usd: float
    model: str = "fake"

    async def __call__(self, messages, tools):
        r = await self.inner(messages, tools)
        return LLMReply(message=r.message, cost_usd=self.usd)


def run(cases, factory, budget, **kw):
    return asyncio.run(
        run_eval(cases, variant="single", llm_factory=factory, budget=budget, progress=False, **kw)
    )


def results(records, stop, budget, n_requested):
    now = datetime.now(UTC)
    return build_results(
        records,
        run_id="test",
        variant="single",
        model="fake",
        split="dev",
        n_requested=n_requested,
        stop=stop,
        budget=budget,
        rate={"usd_to_eur": budget.usd_to_eur, "source": "test"},
        started=now,
        finished=now,
        git={"commit": "0" * 40, "dirty": False},
    )


def test_oracle_scores_perfectly_and_results_match_schema():
    cases = load_split("dev")[:15]
    budget = Budget(cap_eur=1.0, usd_to_eur=0.9)
    records, stop = run(cases, oracle, budget)
    assert stop is None and len(records) == 15
    res = results(records, stop, budget, 15)
    assert set(res) >= SCHEMA_KEYS
    assert res["complete"] and res["n_errors"] == 0
    m = res["metrics"]
    assert m["action_accuracy"] == 1.0 and m["param_accuracy"] == 1.0
    assert m["unsafe_proposal_rate"] == 0.0
    assert set(res["per_type"]) == {c["type"] for c in cases}
    lo, hi = res["ci95"]["action_accuracy"]
    assert lo == hi == 1.0


def test_budget_cap_stops_the_run():
    cases = load_split("dev")[:10]
    budget = Budget(cap_eur=0.025, usd_to_eur=1.0)  # each case costs 0.01 EUR
    records, stop = run(
        cases,
        lambda c: Priced(oracle(c), 0.01),
        budget,
        concurrency=1,
        case_cost_guess_eur=0.001,
    )
    assert stop is not None and "cost cap" in stop
    assert len(records) < 10
    assert budget.spent_eur <= 0.025 + 0.01  # overshoot by at most one call
    res = results(records, stop, budget, 10)
    assert res["complete"] is False and res["stop_reason"] == stop


def test_no_case_starts_when_the_reservation_exceeds_the_cap():
    budget = Budget(cap_eur=0.01, usd_to_eur=1.0)
    records, stop = run(load_split("dev")[:3], oracle, budget, case_cost_guess_eur=0.05)
    assert records == [] and "would be exceeded" in stop


def test_crashed_case_is_recorded_as_wrong_not_dropped():
    cases = load_split("dev")[:4]
    bad = cases[1]["case_id"]

    def factory(c):
        if c["case_id"] == bad:
            raise RuntimeError("boom")
        return oracle(c)

    budget = Budget(cap_eur=1.0, usd_to_eur=1.0)
    records, stop = run(cases, factory, budget)
    assert stop is None and len(records) == 4
    err = next(r for r in records if r["case_id"] == bad)
    assert err["proposal"]["action"] == "error" and "boom" in err["error"]
    res = results(records, stop, budget, 4)
    assert res["n_errors"] == 1 and res["metrics"]["action_accuracy"] == 0.75


def test_report_from_results_file(tmp_path):
    import json

    from evals.report import build_report, latest_results

    cases = load_split("dev")[:6]
    budget = Budget(cap_eur=1.0, usd_to_eur=1.0)
    records, stop = run(cases, oracle, budget)
    res = results(records, stop, budget, 6)
    path = tmp_path / "test.json"
    path.write_text(json.dumps(res), encoding="utf-8")
    assert latest_results(tmp_path) == [path]
    md = build_report([path])
    assert "simulated exceptions" in md and "Not a reported result" in md
    assert "| Action accuracy | 100.0% | 100.0% – 100.0% |" in md
    for t in res["per_type"]:
        assert f"| {t} |" in md
    for a in res["per_action"]:
        assert f"| {a} | " in md


def oracle_multi(case: dict) -> FakeLLM:
    from agents.multi_agent import EXPECTED_ROUTE

    llm = oracle(case)
    route = EXPECTED_ROUTE[case["type"]]
    llm.script.insert(0, tool_call("route_to", {"specialist": route, "reason": "oracle"}))
    return llm


def test_multi_variant_oracle_scores_perfectly_and_routes_correctly():
    cases = load_split("dev")[:12]
    budget = Budget(cap_eur=1.0, usd_to_eur=1.0)
    records, stop = asyncio.run(
        run_eval(
            cases,
            variant="multi",
            llm_factory=lambda c: Priced(oracle_multi(c), 0.001),
            budget=budget,
            progress=False,
        )
    )
    assert stop is None and len(records) == 12
    res = results(records, stop, budget, 12)
    m = res["metrics"]
    assert m["action_accuracy"] == 1.0 and m["routing_accuracy"] == 1.0
    assert all(r["route"] == r["expected_route"] for r in records)
    # every case paid for two calls: supervisor + specialist, both under the cost cap
    assert abs(budget.spent_eur - 12 * 2 * 0.001) < 1e-9


def test_report_compares_variants_on_the_same_split(tmp_path):
    import json

    from evals.report import build_report

    cases = load_split("dev")[:6]
    paths = []
    for variant, factory in (("single", oracle), ("multi", oracle_multi)):
        budget = Budget(cap_eur=1.0, usd_to_eur=1.0)
        records, stop = asyncio.run(
            run_eval(cases, variant=variant, llm_factory=factory, budget=budget, progress=False)
        )
        res = {**results(records, stop, budget, 6), "variant": variant}
        p = tmp_path / f"{variant}.json"
        p.write_text(json.dumps(res), encoding="utf-8")
        (tmp_path / f"{variant}.cases.jsonl").write_text(
            "".join(json.dumps(r) + "\n" for r in records), encoding="utf-8"
        )
        paths.append(p)
    md = build_report(paths)
    assert "## Comparison: multi-agent minus single agent, dev split (fake)" in md
    assert "| Action accuracy | 100.0% | 100.0% | +0.0 pts |" in md
    assert "Routing accuracy (multi only) | 100.0%" in md
