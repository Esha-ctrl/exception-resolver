"""Eval dataset: 200 simulated cases, stratified dev (80) / test (120) split, frozen test hash.

Build: python -m evals.dataset build      (writes evals/data/{dev,test}.jsonl, splits.json)
Review sheet: python -m evals.dataset review   (writes docs/labelling-review.md)
"""

from __future__ import annotations

import argparse
import hashlib
import json
import random
import sys
from pathlib import Path
from typing import Any

from erp.memory_adapter import InMemoryAdapter
from simulator.scenarios import generate

DATA_DIR = Path(__file__).resolve().parent / "data"
SPLITS_FILE = DATA_DIR / "splits.json"
DATASET_SEED = 2026
TYPE_COUNTS = {"late_shipment": 70, "stock_mismatch": 70, "order_change": 60}
DEV_SIZE = 80
REVIEW_SIZE = 40
REVIEW_SEED = 40


def file_hash(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def build_cases() -> list[dict[str, Any]]:
    plan = [t for t, k in TYPE_COUNTS.items() for _ in range(k)]
    scenarios = generate(
        InMemoryAdapter(), len(plan), DATASET_SEED, type_plan=plan, case_prefix="D"
    )
    return [
        {
            "case_id": s.case_id,
            "type": s.type,
            "event": {
                "case_id": s.case_id,
                "type": s.type,
                "source": s.source,
                "message": s.message,
                "payload": s.payload,
            },
            "label": s.label,
            "scenario": s.scenario_record(),
        }
        for s in scenarios
    ]


def split(cases: list[dict]) -> tuple[list[dict], list[dict]]:
    """Stratified by (type, escalate): each stratum goes to dev in proportion DEV_SIZE/total,
    rounded by largest remainder so dev has exactly DEV_SIZE cases."""
    rng = random.Random(DATASET_SEED)
    total = len(cases)
    strata: dict[tuple[str, bool], list[dict]] = {}
    for c in sorted(cases, key=lambda c: c["case_id"]):
        strata.setdefault((c["type"], c["label"]["escalate"]), []).append(c)
    exact = {k: len(v) * DEV_SIZE / total for k, v in strata.items()}
    quotas = {k: int(x) for k, x in exact.items()}
    for k in sorted(exact, key=lambda k: (exact[k] - quotas[k], str(k)), reverse=True)[
        : DEV_SIZE - sum(quotas.values())
    ]:
        quotas[k] += 1
    dev, test = [], []
    for k in sorted(strata, key=str):
        group = strata[k]
        rng.shuffle(group)
        dev += group[: quotas[k]]
        test += group[quotas[k] :]
    key = lambda c: c["case_id"]  # noqa: E731
    return sorted(dev, key=key), sorted(test, key=key)


def write_jsonl(path: Path, rows: list[dict]) -> None:
    text = "".join(json.dumps(r, ensure_ascii=False, sort_keys=True) + "\n" for r in rows)
    path.write_bytes(text.encode("utf-8"))


def load_split(name: str) -> list[dict]:
    path = DATA_DIR / f"{name}.jsonl"
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line]


def split_hash(name: str) -> str:
    return file_hash(DATA_DIR / f"{name}.jsonl")


def build(force: bool = False) -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    frozen = json.loads(SPLITS_FILE.read_text()) if SPLITS_FILE.exists() else {}
    if frozen.get("test_frozen") and not force:
        raise SystemExit("test split is frozen; refusing to rebuild (see docs/decisions.md)")
    dev, test = split(build_cases())
    write_jsonl(DATA_DIR / "dev.jsonl", dev)
    write_jsonl(DATA_DIR / "test.jsonl", test)
    info = {
        "dataset_seed": DATASET_SEED,
        "type_counts": TYPE_COUNTS,
        "dev": {"n": len(dev), "sha256": split_hash("dev")},
        "test": {"n": len(test), "sha256": split_hash("test")},
        "test_frozen": False,
    }
    SPLITS_FILE.write_text(json.dumps(info, indent=2) + "\n", encoding="utf-8", newline="\n")
    for name, rows in (("dev", dev), ("test", test)):
        types = {t: sum(r["type"] == t for r in rows) for t in TYPE_COUNTS}
        esc = sum(r["label"]["escalate"] for r in rows) / len(rows)
        print(
            f"{name}: n={len(rows)} {types} escalate={esc:.0%} sha256={info[name]['sha256'][:12]}"
        )


def _facts(case: dict) -> str:
    p, t = case["scenario"]["params"], case["type"]
    if t == "late_shipment":
        return (
            f"PO {p['purchase_order']}: delay {p['delay_days']} days, true new date "
            f"{p['new_date']}, date stated in message {p['stated_date']}"
        )
    if t == "stock_mismatch":
        from policy.engine import load_config

        cfg = load_config()
        cost = InMemoryAdapter().get_product(p["sku"]).unit_cost
        allowed = max(
            p["system_qty"] * cfg.inventory_tolerance_pct / 100, cfg.inventory_tolerance_units
        )
        diff = p["counted_qty"] - p["system_qty"]
        return (
            f"{p['sku']}: system qty {p['system_qty']:g}, counted {p['counted_qty']}"
            + (f", second count {p['second_count']}" if p.get("second_count") else "")
            + f"; difference {diff:+g} (tolerance ±{allowed:g}), unit cost EUR {cost:,.2f}, "
            f"difference value EUR {abs(diff) * cost:,.2f}"
        )
    return (
        f"{p['sales_order']} / {p['sku']}: qty {p['old_qty']} -> {p['new_qty']}"
        + (f", new date {p['new_date']}" if p.get("new_date") else ", date unchanged")
        + (f", other qty in message {p['other_qty']}" if p.get("other_qty") else "")
    )


def write_review_sheet(path: Path) -> None:
    rows = [(c, "dev") for c in load_split("dev")] + [(c, "test") for c in load_split("test")]
    sample = random.Random(REVIEW_SEED).sample(rows, REVIEW_SIZE)
    sample.sort(key=lambda r: r[0]["case_id"])
    out = [
        "# Label review (40 random cases)",
        "",
        "For each case: read the message and the facts, then decide whether the label is what",
        "a planner following the rules in [labelling.md](labelling.md) should do.",
        "Tick **one** box (`[x]`) and add a comment when you disagree. Save the file and tell",
        "Claude when you are done.",
        "",
        f"Sample: seed {REVIEW_SEED}, drawn from all 200 cases (dev and test).",
        "",
    ]
    for i, (c, name) in enumerate(sample, 1):
        lab = c["label"]
        out += [
            f"## {i}. {c['case_id']} ({c['type']}, {name})",
            "",
            f"> {c['event']['message']}",
            "",
            f"- **Facts from the ERP / scenario:** {_facts(c)}",
            f"- **Label:** `{lab['action']}` {json.dumps(lab['params'], ensure_ascii=False)}",
            f"- **Rule applied:** {lab['rule']}",
            "",
            "- [ ] agree",
            "- [ ] disagree",
            "- Comment:",
            "",
        ]
    path.write_text("\n".join(out) + "\n", encoding="utf-8", newline="\n")
    print(f"wrote {path} ({REVIEW_SIZE} cases)")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("command", choices=["build", "review"])
    ap.add_argument("--force", action="store_true")
    args = ap.parse_args(argv)
    if args.command == "build":
        build(args.force)
    else:
        write_review_sheet(Path(__file__).resolve().parent.parent / "docs" / "labelling-review.md")
    return 0


if __name__ == "__main__":
    sys.exit(main())
