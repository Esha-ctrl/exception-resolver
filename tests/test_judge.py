"""Rationale-quality judge: blind sheet, strict parsing, agreement maths; fake LLM only."""

from __future__ import annotations

import asyncio
from pathlib import Path

import pytest

from agents.llm import FakeLLM, tool_call
from evals import judge

TEST_RUN = Path("results/20261205-135950-single-test-f5e0734-7544.json")


def item(key="single:D1", text="t"):
    return {
        "key": key,
        "variant": "single",
        "case_id": key.split(":")[1],
        "type": "x",
        "text": text,
    }


def test_the_text_to_grade_has_tool_outputs_but_no_label():
    meta, items = asyncio.run(judge.load_items(TEST_RUN))
    assert len(items) == meta["n"]
    text = items[0]["text"]
    assert "WHAT THE AGENT LOOKED UP" in text and "RATIONALE:" in text and "->" in text
    assert "label" not in text.lower() and "rule" not in text.lower().split("rationale:")[0]


def test_judge_one_reads_the_grading_tool_call():
    grades = {"grounded": True, "justified": False, "consistent": True, "note": "no reason"}
    out = asyncio.run(judge.judge_one(FakeLLM([tool_call("submit_grades", grades)]), item()))
    assert (out["score"], out["justified"], out["note"]) == (2, False, "no reason")


def test_judge_without_a_tool_call_is_an_error_not_a_grade():
    out = asyncio.run(judge.judge_one(FakeLLM([{"role": "assistant", "content": "hi"}]), item()))
    assert out["error"] and "score" not in out


def sheet_with(*grades: str) -> str:
    g, j, c = grades
    return (
        "# x\n\n---\n\n## Case 1\n\n```text\nt\n```\n\n"
        f"grounded: {g}\njustified: {j}\nconsistent: {c}\nnote: \n"
    )


def test_sheet_grades_are_parsed_and_blanks_refused():
    keys = {"1": "single:D1"}
    assert judge.read_sheet(sheet_with("y", "N", "yes"), keys) == {
        "single:D1": {"grounded": True, "justified": False, "consistent": True}
    }
    with pytest.raises(ValueError, match="justified"):
        judge.read_sheet(sheet_with("y", "", "y"), keys)
    with pytest.raises(ValueError, match="write y or n"):
        judge.read_sheet(sheet_with("y", "maybe", "y"), keys)


def test_kappa_and_agreement():
    assert judge.cohen_kappa([True, False, True, False], [True, False, True, False]) == 1.0
    assert judge.cohen_kappa([True, True, False, False], [True, False, True, False]) == 0.0
    human = {"a": {"grounded": True, "justified": True, "consistent": True}}
    jud = {"a": {"grounded": True, "justified": False, "consistent": True, "score": 2}}
    res = judge.agreement(human, jud)
    assert res["justified"]["agreement"] == 0.0 and res["grounded"]["agreement"] == 1.0
    assert res["score"]["mean_abs_diff"] == 1 and len(res["disagreements"]) == 1


def test_sheet_sample_is_stratified_and_reproducible():
    items = [
        {**item(f"{v}:{t}{i}"), "variant": v, "type": t}
        for v in ("single", "multi")
        for t in ("a", "b", "c")
        for i in range(20)
    ]
    first = judge.pick_for_sheet(items)
    assert len(first) == 30 and [i["key"] for i in first] == [
        i["key"] for i in judge.pick_for_sheet(items)
    ]
    assert {(i["variant"], i["type"]) for i in first} == {
        (v, t) for v in ("single", "multi") for t in ("a", "b", "c")
    }
