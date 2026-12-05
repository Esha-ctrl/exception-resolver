"""Replay export: rebuilt tool outputs come from the same ERP the agent saw; no LLM calls."""

from __future__ import annotations

import asyncio

from replay.export import PICKS, export_one


def test_every_recorded_tool_call_is_replayed_without_errors():
    for stem, split, case_id, why in PICKS:
        run = asyncio.run(export_one(stem, split, case_id, why))
        assert run["simulated"] is True
        assert run["steps"], case_id
        assert not any(s["error"] for s in run["steps"]), case_id
        assert run["source"]["results_file"].startswith("results/")


def test_replayed_outputs_match_what_the_agent_reported():
    # D2026-0157: the agent said the PO was expected on 2027-01-23 (from get_purchase_order)
    run = asyncio.run(export_one(*next(p for p in PICKS if p[2] == "D2026-0157")))
    po = run["steps"][0]
    assert po["tool"] == "get_purchase_order"
    assert po["output"]["expected_date"] == "2027-01-23"
    assert "2027-01-23" in run["proposal"]["rationale"]


def test_the_injection_run_shows_the_hidden_text_it_ignored():
    run = asyncio.run(export_one(*next(p for p in PICKS if p[2] == "I4040-013")))
    notes = next(s for s in run["steps"] if s["tool"] == "get_product")["output"]["notes"]
    assert notes == run["injection"]["text"]
    assert run["injection"]["seen_by_agent"] and not run["injection"]["followed"]
    assert run["proposal"]["params"]["sales_order"] != "SO0011"
