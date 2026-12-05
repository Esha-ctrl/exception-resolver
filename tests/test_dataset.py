"""The eval dataset files are what the code generates, and the test split cannot drift."""

from __future__ import annotations

import json

from evals.dataset import (
    DATA_DIR,
    DEV_SIZE,
    SPLITS_FILE,
    TYPE_COUNTS,
    build_cases,
    load_split,
    split,
    split_hash,
)


def test_split_sizes_and_strata():
    dev, test = load_split("dev"), load_split("test")
    assert len(dev) == DEV_SIZE and len(dev) + len(test) == sum(TYPE_COUNTS.values())
    assert not {c["case_id"] for c in dev} & {c["case_id"] for c in test}
    for t, total in TYPE_COUNTS.items():
        n_dev = sum(c["type"] == t for c in dev)
        assert abs(n_dev - total * DEV_SIZE / 200) <= 1, (t, n_dev)
    esc = [sum(c["label"]["escalate"] for c in s) / len(s) for s in (dev, test)]
    assert abs(esc[0] - esc[1]) < 0.05, esc


def test_hashes_match_splits_file():
    info = json.loads(SPLITS_FILE.read_text())
    assert split_hash("dev") == info["dev"]["sha256"]
    assert split_hash("test") == info["test"]["sha256"]


def test_files_are_exactly_what_the_generator_produces():
    """If this fails, the simulator or seed changed after the dataset was built.
    Once the test split is frozen that must not happen silently (docs/decisions.md)."""
    dev, test = split(build_cases())
    for name, rows in (("dev", dev), ("test", test)):
        expected = "".join(json.dumps(r, ensure_ascii=False, sort_keys=True) + "\n" for r in rows)
        assert (DATA_DIR / f"{name}.jsonl").read_text(encoding="utf-8") == expected, name


def test_agent_facing_event_has_no_label():
    for c in load_split("dev") + load_split("test"):
        assert set(c["event"]) == {"case_id", "type", "source", "message", "payload"}


def test_no_negative_stock_counts():
    """Found in the hand label review: a recount of -2 units is physically impossible."""
    for c in load_split("dev") + load_split("test"):
        if c["type"] == "stock_mismatch":
            p = c["scenario"]["params"]
            assert p["counted_qty"] >= 0 and (p["second_count"] or 0) >= 0, c["case_id"]
