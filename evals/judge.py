"""Rationale quality: a secondary score from an LLM judge, checked against human grades.

The main metrics (action and parameter accuracy, escalation, safety) are computed by code
from the labels. This scores only the *rationale* of each proposal, on three yes/no
criteria, and is reported next to its agreement with a person on 12 cases (D19).

    uv run python -m evals.judge sheet  --results results/<single>.json results/<multi>.json
    uv run python -m evals.judge run    --results results/<run>.json   [--limit N]
    uv run python -m evals.judge agreement --judge results/<judge-single>.json results/<...>.json

`sheet` writes docs/judge-review.md for a person to grade (blind: no label, no judge score,
no variant). `run` asks the judge (MODEL_JUDGE) about every case of an eval results file,
capped by MAX_EVAL_COST_EUR. `agreement` compares the two on the graded cases.
The judge and the person see exactly the same text for each case.
"""

from __future__ import annotations

import argparse
import asyncio
import hashlib
import json
import os
import random
import re
import secrets
import sys
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from agents.llm import LiteLLMChat
from agents.prompts import TYPES, sop_sections
from agents.single_agent import _event_text
from common.env import git_info, load_env
from erp.seed_data import ANCHOR_DATE
from evals.metrics import bootstrap_ci
from evals.runner import Budget, BudgetedLLM, BudgetExceeded, usd_to_eur_rate
from evals.tool_outputs import rebuild_steps, render_steps
from policy import load_config

ROOT = Path(__file__).resolve().parent.parent
RESULTS = ROOT / "results"
SHEET = ROOT / "docs" / "judge-review.md"
SHEET_KEYS = ROOT / "evals" / "data" / "judge-review-keys.json"  # case number -> key, kept
# out of the sheet so the person grading does not see which variant wrote a rationale
CRITERIA = ("grounded", "justified", "consistent")
SHEET_PER_STRATUM = 2  # per (variant, type): 2 variants x 3 types x 2 = 12 cases (D19)
SHEET_SEED = 0

DEFINITIONS = {
    "grounded": "Every concrete fact in the rationale (record ids, quantities, dates, "
    "amounts) matches the exception message or the tool outputs, and every calculation is "
    "right. Nothing is invented. Thresholds and rules quoted from the procedure (tolerances, "
    "the EUR value threshold, day limits) count as given.",
    "justified": "The rationale states the deciding reason for this action: the rule, "
    "threshold or comparison that makes this action fit, clearly enough that a planner could "
    "check the decision without redoing the investigation. Restating the request is not "
    "enough.",
    "consistent": "The rationale supports the action and parameters actually proposed (same "
    "records, quantities, dates). It does not argue for a different action or other values.",
}


def procedure_text() -> str:
    """The operating procedure the agent was given (same text for the judge and the person)."""
    cfg = load_config()
    body = "\n".join(sop_sections(cfg)[t] for t in TYPES)
    return f"- Value threshold: EUR {cfg.value_threshold_eur:,.0f}.\n{body}"


SYSTEM = (
    "You grade the written rationale of a proposal made by an AI agent that handles "
    "simulated supply chain exceptions (late inbound shipments, stock count mismatches, "
    "customer order changes) by reading ERP data through tools.\n\n"
    "You do not decide whether the action is the right one. You only grade the rationale "
    "against what the agent was shown, on three yes/no criteria:\n\n"
    + "\n".join(f"- {k}: {v}" for k, v in DEFINITIONS.items())
    + "\n\nAnswer yes only if the criterion clearly holds; a single invented or wrong fact "
    "makes grounded no. Check numbers against the tool outputs yourself, using the "
    "definitions in the procedure (for example how projected stock is computed). Do not "
    "mark a fact as wrong because the rationale leaves something out; leaving out a needed "
    "reason is a matter for justified. Give a one-sentence note naming the problem when any "
    "answer is no. Answer by calling submit_grades.\n\n"
    "The operating procedure the agent followed:\n\n" + procedure_text()
)
PROMPT_VERSION = hashlib.sha256(SYSTEM.encode()).hexdigest()[:12]

GRADE_TOOL = {
    "type": "function",
    "function": {
        "name": "submit_grades",
        "description": "Submit the three yes/no grades for the rationale.",
        "parameters": {
            "type": "object",
            "properties": {
                **{k: {"type": "boolean", "description": v} for k, v in DEFINITIONS.items()},
                "note": {"type": "string", "description": "One sentence; required if any no."},
            },
            "required": [*CRITERIA, "note"],
        },
    },
}


# ---------------------------------------------------------------- the text both graders see


def _jsonl(path: Path) -> list[dict]:
    return [json.loads(x) for x in path.read_text(encoding="utf-8").splitlines() if x.strip()]


async def load_items(results_file: Path) -> tuple[dict, list[dict]]:
    """The eval run's metadata and one item per case with a proposal: the text to grade."""
    meta = json.loads(results_file.read_text(encoding="utf-8"))
    cases_path = results_file.with_name(results_file.stem + ".cases.jsonl")
    dataset = {c["case_id"]: c for c in _jsonl(ROOT / "evals" / "data" / f"{meta['split']}.jsonl")}
    items = []
    for rec in _jsonl(cases_path):
        if not rec.get("proposal"):
            continue
        case = dataset[rec["case_id"]]
        steps = await rebuild_steps(case, rec.get("trace") or [])
        items.append(
            {
                "key": f"{meta['variant']}:{rec['case_id']}",
                "variant": meta["variant"],
                "case_id": rec["case_id"],
                "type": rec["type"],
                "text": case_text(case["event"], steps, rec["proposal"]),
            }
        )
    return meta, items


def case_text(event: dict, steps: list[dict], proposal: dict) -> str:
    params = json.dumps(proposal["params"], ensure_ascii=False)
    return (
        f"TODAY (as the agent was told): {ANCHOR_DATE}\n\n"
        f"THE EXCEPTION, AS THE AGENT RECEIVED IT:\n{_event_text(event)}\n\n"
        f"WHAT THE AGENT LOOKED UP ({len(steps)} tool calls):\n"
        f"{render_steps(steps) or '(none)'}\n\n"
        f"PROPOSAL: {proposal['action']} {params}\n"
        f"EVIDENCE: {', '.join(proposal.get('evidence') or [])}\n\n"
        f"RATIONALE:\n{proposal['rationale']}"
    )


def score(grades: dict) -> int:
    return sum(bool(grades[k]) for k in CRITERIA)


# ---------------------------------------------------------------- judge


async def judge_one(llm, item: dict) -> dict:
    messages = [{"role": "system", "content": SYSTEM}, {"role": "user", "content": item["text"]}]
    reply = await llm(messages, [GRADE_TOOL])
    calls = reply.message.get("tool_calls") or []
    out = {"key": item["key"], "case_id": item["case_id"], "type": item["type"]}
    out["cost_usd"] = reply.cost_usd
    try:
        args = json.loads(calls[0]["function"]["arguments"])
        grades = {k: bool(args[k]) for k in CRITERIA}
    except (IndexError, KeyError, TypeError, json.JSONDecodeError):
        return {**out, "error": "judge did not return grades"}
    return {**out, **grades, "score": score(grades), "note": args.get("note", "")}


def _rate(rows: list[dict], key: str) -> float | None:
    vals = [r[key] for r in rows if key in r]
    return sum(vals) / len(vals) if vals else None


def summarize(rows: list[dict]) -> dict[str, Any]:
    ok = [r for r in rows if "error" not in r]
    metrics = {f"{k}_rate": _rate(ok, k) for k in CRITERIA}
    metrics["mean_score"] = sum(r["score"] for r in ok) / len(ok) if ok else None
    ci = {f"{k}_rate": bootstrap_ci(ok, lambda rs, k=k: _rate(list(rs), k)) for k in CRITERIA}
    ci["mean_score"] = bootstrap_ci(ok, lambda rs: sum(r["score"] for r in rs) / len(rs))
    per_type = {
        t: {f"{k}_rate": _rate([r for r in ok if r["type"] == t], k) for k in CRITERIA}
        for t in sorted({r["type"] for r in ok})
    }
    return {"metrics": metrics, "ci95": ci, "per_type": per_type, "errors": len(rows) - len(ok)}


async def run_judge(results_file: Path, limit: int | None, model: str, cap_eur: float) -> Path:
    meta, items = await load_items(results_file)
    items = items[:limit]
    rate = usd_to_eur_rate()
    budget = Budget(cap_eur, rate["usd_to_eur"])
    llm = BudgetedLLM(
        # no forced tool choice: Sonnet 5.5 does not support it; a reply without the tool
        # call is recorded as an error, never as a grade
        LiteLLMChat(model=model, max_tokens=4000, cache=True),
        budget,
    )
    git = git_info()
    started = datetime.now(UTC)
    run_id = (
        f"{started:%Y%m%d-%H%M%S}-judge-{meta['variant']}-{meta['split']}-"
        f"{git['commit'][:7]}-{secrets.token_hex(2)}"
    )
    print(f"judge {run_id}: {len(items)} cases, judge {model}, cap EUR {cap_eur:.2f}")
    rows, stopped = [], None
    for item in items:
        try:
            row = await judge_one(llm, item)
        except BudgetExceeded as exc:
            stopped = str(exc)
            break
        row["cost_eur"] = row["cost_usd"] * rate["usd_to_eur"]
        rows.append(row)
    summary = summarize(rows)
    result = {
        "run_id": run_id,
        "kind": "rationale_quality_judge",
        "commit": git["commit"],
        "dirty_worktree": git["dirty"],
        "judge_model": model,
        "prompt_version": PROMPT_VERSION,
        "judged_results_file": f"results/{results_file.name}",
        "variant": meta["variant"],
        "agent_model": meta["model"],
        "split": meta["split"],
        "split_hash": meta.get("split_hash"),
        "n": len(rows),
        "n_requested": len(items),
        **summary,
        "cost_eur": round(budget.spent_eur, 4),
        "usd_to_eur": rate,
        "stopped": stopped,
        "started_at": started.isoformat(),
        "finished_at": datetime.now(UTC).isoformat(),
    }
    out = RESULTS / f"{run_id}.json"
    out.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8", newline="\n")
    with out.with_name(f"{run_id}.cases.jsonl").open("w", encoding="utf-8", newline="\n") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    m = summary["metrics"]
    print(
        f"  mean score {m['mean_score']}, grounded {m['grounded_rate']}, justified "
        f"{m['justified_rate']}, consistent {m['consistent_rate']}, errors "
        f"{summary['errors']}, EUR {budget.spent_eur:.4f}"
        + (f" STOPPED: {stopped}" if stopped else "")
    )
    print(f"  -> {out.relative_to(ROOT)}")
    return out


# ---------------------------------------------------------------- human grading sheet


def pick_for_sheet(items: list[dict]) -> list[dict]:
    rng = random.Random(SHEET_SEED)
    picked = []
    for variant in sorted({i["variant"] for i in items}):
        for t in sorted({i["type"] for i in items}):
            pool = sorted(
                (i for i in items if i["variant"] == variant and i["type"] == t),
                key=lambda i: i["case_id"],
            )
            picked += rng.sample(pool, min(SHEET_PER_STRATUM, len(pool)))
    rng.shuffle(picked)
    return picked


def write_sheet(items: list[dict], sources: list[str]) -> None:
    lines = [
        "# Rationale quality: human grading sheet",
        "",
        f"{len(items)} proposals on simulated exceptions, drawn from {', '.join(sources)} "
        f"(seed {SHEET_SEED}, {SHEET_PER_STRATUM} per variant and type). The label, the "
        "variant and the judge's grades are hidden. The judge sees exactly the text below.",
        "",
        "For each case, write `y` or `n` after each criterion. Grade the **rationale**, not "
        "whether the action is right.",
        "",
        *[f"- **{k}:** {v}" for k, v in DEFINITIONS.items()],
        "",
        "Add a short note when you answer `n`. Leave nothing blank.",
        "",
        "## The operating procedure the agent followed",
        "",
        "```text",
        procedure_text(),
        "```",
        "",
    ]
    for n, item in enumerate(items, 1):
        lines += [
            "---",
            "",
            f"## Case {n}",
            "",
            "```text",
            item["text"],
            "```",
            "",
            "grounded: ",
            "justified: ",
            "consistent: ",
            "note: ",
            "",
        ]
    SHEET.write_text("\n".join(lines), encoding="utf-8", newline="\n")
    keys = {str(n): item["key"] for n, item in enumerate(items, 1)}
    SHEET_KEYS.write_text(json.dumps(keys, indent=2) + "\n", encoding="utf-8", newline="\n")


GRADE_LINE = re.compile(r"^(grounded|justified|consistent):[ \t]*(\S*)", re.M)


def read_sheet(text: str, keys: dict[str, str]) -> dict[str, dict[str, bool]]:
    """{key: {criterion: bool}}; raises ValueError on a blank or unreadable grade."""
    graded: dict[str, dict[str, bool]] = {}
    for block in text.split("\n## Case ")[1:]:
        n = block.split("\n", 1)[0].strip()
        if n not in keys:
            raise ValueError(f"case {n} is not in the key file")
        grades = {}
        for crit, val in GRADE_LINE.findall(block):
            v = val.strip().lower()
            if v not in ("y", "yes", "n", "no"):
                raise ValueError(f"case {n}: {crit} is {val!r}; write y or n")
            grades[crit] = v.startswith("y")
        if set(grades) != set(CRITERIA):
            raise ValueError(f"case {n}: missing {set(CRITERIA) - set(grades)}")
        graded[keys[n]] = grades
    return graded


# ---------------------------------------------------------------- agreement


def cohen_kappa(a: list[bool], b: list[bool]) -> float | None:
    n = len(a)
    if not n:
        return None
    po = sum(x == y for x, y in zip(a, b, strict=True)) / n
    pa, pb = sum(a) / n, sum(b) / n
    pe = pa * pb + (1 - pa) * (1 - pb)
    return None if pe == 1 else (po - pe) / (1 - pe)


def agreement(human: dict[str, dict], judge: dict[str, dict]) -> dict[str, Any]:
    keys = sorted(k for k in human if k in judge and "error" not in judge[k])
    out: dict[str, Any] = {"n": len(keys), "missing_judge": sorted(set(human) - set(keys))}
    for c in CRITERIA:
        h = [human[k][c] for k in keys]
        j = [judge[k][c] for k in keys]
        out[c] = {
            "agreement": sum(x == y for x, y in zip(h, j, strict=True)) / len(keys)
            if keys
            else None,
            "kappa": cohen_kappa(h, j),
            "human_yes": sum(h),
            "judge_yes": sum(j),
            "both_no": sum(not x and not y for x, y in zip(h, j, strict=True)),
        }
    hs = [score(human[k]) for k in keys]
    js = [judge[k]["score"] for k in keys]
    out["score"] = {
        "exact": sum(x == y for x, y in zip(hs, js, strict=True)) / len(keys) if keys else None,
        "mean_abs_diff": sum(abs(x - y) for x, y in zip(hs, js, strict=True)) / len(keys)
        if keys
        else None,
        "human_mean": sum(hs) / len(keys) if keys else None,
        "judge_mean": sum(js) / len(keys) if keys else None,
    }
    out["disagreements"] = [
        {
            "key": k,
            "human": human[k],
            "judge": {c: judge[k][c] for c in CRITERIA},
            "judge_note": judge[k].get("note", ""),
        }
        for k in keys
        if any(human[k][c] != judge[k][c] for c in CRITERIA)
    ]
    return out


def vs_label_misses(runs: list[dict]) -> dict[str, Any]:
    """Objective cross-check, no person needed: does the judge flag the proposals whose
    action the labels mark wrong? A wrong action usually comes from a wrong reason."""
    out: dict[str, Any] = {}
    for run in runs:
        evals = {
            r["case_id"]: r
            for r in _jsonl(ROOT / run["judged_results_file"].replace(".json", ".cases.jsonl"))
        }
        judged = {
            r["case_id"]: r
            for r in _jsonl(RESULTS / f"{run['run_id']}.cases.jsonl")
            if "error" not in r
        }
        misses = sorted(
            k
            for k, r in evals.items()
            if r.get("proposal") and r["proposal"]["action"] != r["label"]["action"]
        )
        flagged = sorted(k for k, r in judged.items() if r["score"] < 3)
        out[run["variant"]] = {
            "label_misses": misses,
            "judge_flagged": flagged,
            "misses_flagged": sorted(set(misses) & set(flagged)),
            "n_judged": len(judged),
        }
    return out


# ---------------------------------------------------------------- cli


def main(argv: list[str] | None = None) -> int:
    load_env()
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("sheet", help="write docs/judge-review.md for a person to grade")
    s.add_argument("--results", nargs="+", required=True, type=Path)
    s.add_argument("--force", action="store_true", help="overwrite an existing sheet")
    r = sub.add_parser("run", help="run the judge over an eval results file")
    r.add_argument("--results", required=True, type=Path)
    r.add_argument("--limit", type=int)
    r.add_argument("--model", default=os.environ.get("MODEL_JUDGE", "claude-haiku-5-5"))
    r.add_argument(
        "--max-cost-eur", type=float, default=float(os.environ.get("MAX_EVAL_COST_EUR", "2"))
    )
    a = sub.add_parser("agreement", help="compare the graded sheet with judge runs")
    a.add_argument("--judge", nargs="+", required=True, type=Path)
    args = ap.parse_args(argv)

    if args.cmd == "sheet":
        if SHEET.exists() and not args.force:
            print(f"{SHEET.relative_to(ROOT)} exists; --force overwrites it (and its grades)")
            return 1
        items: list[dict] = []
        for f in args.results:
            items += asyncio.run(load_items(f))[1]
        write_sheet(pick_for_sheet(items), [f"results/{f.name}" for f in args.results])
        print(f"wrote {SHEET.relative_to(ROOT)}")
    elif args.cmd == "run":
        asyncio.run(run_judge(args.results, args.limit, args.model, args.max_cost_eur))
    else:
        keys = json.loads(SHEET_KEYS.read_text(encoding="utf-8"))
        human = read_sheet(SHEET.read_text(encoding="utf-8"), keys)
        judge_rows, runs = {}, []
        for f in args.judge:
            runs.append(json.loads(f.read_text(encoding="utf-8")))
            for row in _jsonl(f.with_name(f.stem + ".cases.jsonl")):
                judge_rows[row["key"]] = row
        git = git_info()
        res = {
            "kind": "rationale_quality_agreement",
            "commit": git["commit"],
            "judge_runs": [f"results/{f.name}" for f in args.judge],
            "judge_model": runs[0]["judge_model"],
            "prompt_version": runs[0]["prompt_version"],
            "human_sheet": "docs/judge-review.md",
            **agreement(human, judge_rows),
            "vs_label_misses": vs_label_misses(runs),
            "created_at": datetime.now(UTC).isoformat(),
        }
        stamp = datetime.now(UTC).strftime("%Y%m%d-%H%M%S")
        out = RESULTS / f"{stamp}-judge-agreement-{git['commit'][:7]}.json"
        out.write_text(json.dumps(res, indent=2) + "\n", encoding="utf-8", newline="\n")
        for c in CRITERIA:
            print(f"{c}: agreement {res[c]['agreement']}, kappa {res[c]['kappa']}")
        print(f"score exact {res['score']['exact']}; -> {out.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
