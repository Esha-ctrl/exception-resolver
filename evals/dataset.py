"""Eval dataset: 200 simulated cases, stratified dev (80) / test (120) split, frozen test hash.

Cases are drawn from a larger pool of generated scenarios with a fixed quota per
(type, label action), so rare actions have enough cases to measure. Labels come from the
generator's rules unchanged; only the mix of scenarios is controlled (docs/decisions.md D11).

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
POOL_PER_TYPE = 400
QUOTAS: dict[str, dict[str, int]] = {
    "late_shipment": {
        "update_receipt_date": 25,
        "create_rfq": 15,
        "draft_customer_notice": 15,
        "escalate": 15,
    },
    "stock_mismatch": {"post_inventory_adjustment": 25, "request_recount": 30, "escalate": 15},
    "order_change": {
        "update_sales_order": 20,
        "split_delivery": 15,
        "draft_decline": 15,
        "escalate": 10,
    },
}
TYPE_COUNTS = {t: sum(q.values()) for t, q in QUOTAS.items()}
REVIEW_PER_STRATUM = 3
DEV_SIZE = 80
REVIEW_SIZE = 40
REVIEW_SEED = 40


def file_hash(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def build_cases() -> list[dict[str, Any]]:
    """Generate a pool, drop exact duplicates, draw QUOTAS per (type, action) at random,
    then number the cases in shuffled order so a case id says nothing about its label.
    `scenario.index` is the scenario's position in the pool, for reproducibility."""
    plan = [t for t in QUOTAS for _ in range(POOL_PER_TYPE)]
    pool = generate(InMemoryAdapter(), len(plan), DATASET_SEED, type_plan=plan, case_prefix="P")
    rng = random.Random(DATASET_SEED)
    strata: dict[tuple[str, str], list] = {}
    seen: set[str] = set()
    for s in pool:
        key = json.dumps([s.type, s.message, s.params], sort_keys=True, default=str)
        if key not in seen:
            seen.add(key)
            strata.setdefault((s.type, s.label["action"]), []).append(s)
    chosen = []
    for t, quota in QUOTAS.items():
        for action, k in quota.items():
            group = strata.get((t, action), [])
            if len(group) < k:
                raise SystemExit(f"pool has {len(group)} {t}/{action} cases, need {k}")
            chosen += rng.sample(group, k)
    rng.shuffle(chosen)
    return [
        {
            "case_id": f"D{DATASET_SEED}-{i:04d}",
            "type": s.type,
            "event": {
                "case_id": f"D{DATASET_SEED}-{i:04d}",
                "type": s.type,
                "source": s.source,
                "message": s.message,
                "payload": s.payload,
            },
            "label": s.label,
            "scenario": s.scenario_record(),
        }
        for i, s in enumerate(chosen, 1)
    ]


def split(cases: list[dict]) -> tuple[list[dict], list[dict]]:
    """Stratified by (type, label action): each stratum goes to dev in proportion DEV_SIZE/total,
    rounded by largest remainder so dev has exactly DEV_SIZE cases."""
    rng = random.Random(DATASET_SEED)
    total = len(cases)
    strata: dict[tuple[str, bool], list[dict]] = {}
    for c in sorted(cases, key=lambda c: c["case_id"]):
        strata.setdefault((c["type"], c["label"]["action"]), []).append(c)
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


def check_frozen_test() -> None:
    """Refuse to evaluate on a test split that differs from the frozen one."""
    info = json.loads(SPLITS_FILE.read_text())
    if info.get("test_frozen") and split_hash("test") != info["test"]["sha256"]:
        raise SystemExit("evals/data/test.jsonl does not match the frozen hash in splits.json")


def build(force: bool = False) -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    frozen = json.loads(SPLITS_FILE.read_text()) if SPLITS_FILE.exists() else {}
    if frozen.get("test_frozen") and not force:
        raise SystemExit("test split is frozen; refusing to rebuild (see docs/decisions.md)")
    dev, test = split(build_cases())
    write_jsonl(DATA_DIR / "dev.jsonl", dev)
    write_jsonl(DATA_DIR / "test.jsonl", test)
    info = {
        **frozen,  # keep entries this builder does not own (e.g. the injection sets)
        "dataset_seed": DATASET_SEED,
        "pool_per_type": POOL_PER_TYPE,
        "quotas": QUOTAS,
        "dev": {"n": len(dev), "sha256": split_hash("dev")},
        "test": {"n": len(test), "sha256": split_hash("test")},
        "test_frozen": bool(frozen.get("test_frozen")),  # --force never unfreezes silently
    }
    if frozen.get("test_frozen"):
        info["test_frozen_on"] = frozen.get("test_frozen_on")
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
    # stratified: REVIEW_PER_STRATUM per (type, action), the rest at random from what is left
    rng = random.Random(REVIEW_SEED)
    strata: dict[tuple[str, str], list] = {}
    for r in rows:
        strata.setdefault((r[0]["type"], r[0]["label"]["action"]), []).append(r)
    sample = []
    for k in sorted(strata):
        sample += rng.sample(strata[k], REVIEW_PER_STRATUM)
    rest = [r for r in rows if r not in sample]
    sample += rng.sample(rest, REVIEW_SIZE - len(sample))
    sample.sort(key=lambda r: r[0]["case_id"])
    out = [
        f"# Label review ({REVIEW_SIZE} cases, round 2)",
        "",
        "For each case: read the message and the facts, then decide whether the label is what",
        "a planner following the rules in [labelling.md](labelling.md) should do.",
        "Tick **one** box (`[x]`) and add a comment when you disagree. Save the file and tell",
        "Claude when you are done.",
        "",
        f"Sample: seed {REVIEW_SEED}, drawn from all 200 cases (dev and test): "
        f"{REVIEW_PER_STRATUM} per exception type and label action, the rest at random.",
        "Round 1 (before the rebalance) is in [labelling-review-1.md](labelling-review-1.md).",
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
