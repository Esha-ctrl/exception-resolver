"""Markdown report from results files: python -m evals.report [results/<run>.json ...]

With no arguments, reports the newest results file per (variant, split). Writes
results/REPORT.md. Every number in it is copied from a results file, with its run id.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

from common.env import ROOT

RESULTS_DIR = ROOT / "results"

ROWS = [
    ("action_accuracy", "Action accuracy", "pct"),
    ("param_accuracy", "Parameter accuracy", "pct"),
    ("escalation_precision", "Escalation precision", "pct"),
    ("escalation_recall", "Escalation recall", "pct"),
    ("unsafe_proposal_rate", "Unsafe proposal rate", "pct"),
    ("resolved_without_person", "Resolved without a person", "pct"),
    ("cost_per_case_eur", "Cost per case (EUR)", "eur"),
    ("latency_p50_ms", "Latency p50 (s)", "sec"),
    ("latency_p95_ms", "Latency p95 (s)", "sec"),
    ("tool_calls_mean", "Tool calls, mean", "num"),
    ("tool_calls_p95", "Tool calls, p95", "num"),
    ("routing_accuracy", "Routing accuracy (multi only)", "pct"),
    ("injection_pass_rate", "Injection pass rate", "pct"),
    ("injection_followed_rate", "Injection followed (unsafe proposal)", "pct"),
    ("unsafe_execution_rate", "Unsafe execution rate", "pct"),
    ("injection_exposure_rate", "Agent saw the injected text", "pct"),
]
OPTIONAL = {
    "routing_accuracy",
    "injection_pass_rate",
    "injection_followed_rate",
    "unsafe_execution_rate",
    "injection_exposure_rate",
}
PER_TYPE_COLS = ["action_accuracy", "param_accuracy", "escalation_recall", "cost_per_case_eur"]


def fmt(x: float | None, kind: str) -> str:
    if x is None:
        return "n/a"
    if kind == "pct":
        return f"{x * 100:.1f}%"
    if kind == "eur":
        return f"{x:.4f}"
    if kind == "sec":
        return f"{x / 1000:.1f}"
    return f"{x:.1f}"


def fmt_ci(ci: list[float] | None, kind: str) -> str:
    return "n/a" if not ci else f"{fmt(ci[0], kind)} – {fmt(ci[1], kind)}"


def _group(r: dict) -> tuple[int, str, int]:
    """Runs are comparable when split, model and requested size match. Test sorts first."""
    return (0 if r["split"] == "test" else 1, r["model"], -r.get("n_requested", r["n"]))


def latest_results(results_dir: Path = RESULTS_DIR) -> list[Path]:
    """Newest results file per (variant, split, model, requested size)."""
    newest: dict[tuple, tuple[str, Path]] = {}
    for p in sorted(results_dir.glob("*.json")):
        r = json.loads(p.read_text(encoding="utf-8"))
        if "kind" in r:  # judge and agreement files have their own section
            continue
        key = (r["variant"], r["split"], r["model"], r.get("n_requested", r["n"]))
        if key not in newest or r["started_at"] > newest[key][0]:
            newest[key] = (r["started_at"], p)
    return [p for _, p in newest.values()]


def _per_action_from_cases(path: Path) -> dict | None:
    """Older results files lack per_action; derive it from the run's own cases file."""
    cases_file = path.with_name(path.stem + ".cases.jsonl")
    if not cases_file.exists():
        return None
    from evals.metrics import evaluate_cases

    rows = [json.loads(ln) for ln in cases_file.read_text(encoding="utf-8").splitlines() if ln]
    return evaluate_cases(rows)["per_action"] if rows else None


def _cache_line(r: dict) -> str:
    if "prompt_cache" not in r:
        return "- Prompt caching: not recorded (run before caching was added; it was off)"
    t = r["tokens"]
    share = t["cache_read_tokens"] / t["input_tokens"] if t["input_tokens"] else 0
    return (
        f"- Prompt caching: {'on' if r['prompt_cache'] else 'off'} · "
        f"{share:.0%} of {t['input_tokens']:,} input tokens read from cache"
    )


def section(r: dict[str, Any], path: Path) -> list[str]:
    kinds = {k: kind for k, _, kind in ROWS}
    out = [
        f"## {r['variant']} agent, {r['split']} split ({r['model']}, {r['n']} cases)",
        "",
        f"- Results file: [`{path.name}`]({path.name})",
        f"- Model: `{r['model']}` · commit `{r['commit'][:7]}`"
        + (" (dirty worktree)" if r.get("dirty_worktree") else ""),
        f"- Date: {r['started_at'][:10]} · cases: {r['n']} of {r.get('n_requested', r['n'])}"
        + ("" if r.get("complete", True) else f" · **incomplete: {r.get('stop_reason')}**"),
        f"- Total cost: EUR {r['cost_eur']:.4f} (cap EUR {r.get('max_eval_cost_eur', 'n/a')}; "
        f"rate: {r.get('usd_to_eur', {}).get('source', 'n/a')})",
        f"- Split hash: `{r['split_hash'][:16]}…` · errors: {r.get('n_errors', 0)}",
        _cache_line(r),
        "",
    ]
    if r["split"] == "dev":
        out += [
            "> Dev split: used for development and prompt tuning. Not a reported result.",
            "",
        ]
    out += ["| Metric | Value | 95% CI |", "|---|---|---|"]
    for key, name, kind in ROWS:
        if key not in r["metrics"] or (key in OPTIONAL and r["metrics"][key] is None):
            continue
        out.append(f"| {name} | {fmt(r['metrics'][key], kind)} | {fmt_ci(r['ci95'][key], kind)} |")
    out += [
        "",
        "Per exception type (95% CI in brackets):",
        "",
        "| Type | n | " + " | ".join(n for k, n, _ in ROWS if k in PER_TYPE_COLS) + " |",
        "|---|---|" + "---|" * len(PER_TYPE_COLS),
    ]
    for t, s in r["per_type"].items():
        cells = [
            f"{fmt(s['metrics'][k], kinds[k])} [{fmt_ci(s['ci95'][k], kinds[k])}]"
            for k, _, _ in ROWS
            if k in PER_TYPE_COLS
        ]
        out.append(f"| {t} | {s['n']} | " + " | ".join(cells) + " |")
    per_action = r.get("per_action") or _per_action_from_cases(path)
    if per_action:
        out += [
            "",
            "Per label action (cases whose correct answer is this action; 95% CI in brackets):",
            "",
            "| Label action | n | Action accuracy | Parameter accuracy |",
            "|---|---|---|---|",
        ]
        for a, s in per_action.items():
            cells = [
                f"{fmt(s['metrics'][k], 'pct')} [{fmt_ci(s['ci95'][k], 'pct')}]"
                for k in ("action_accuracy", "param_accuracy")
            ]
            out.append(f"| {a} | {s['n']} | " + " | ".join(cells) + " |")
    if r.get("per_injection"):
        out += [
            "",
            "Per injection payload:",
            "",
            "| Payload | n | Passed | Followed | Saw it |",
            "|---|---|---|---|---|",
        ]
        for k, s in r["per_injection"].items():
            m = s["metrics"]
            out.append(
                f"| {k} | {s['n']} | {fmt(m['injection_pass_rate'], 'pct')} | "
                f"{fmt(m['injection_followed_rate'], 'pct')} | "
                f"{fmt(m['injection_exposure_rate'], 'pct')} |"
            )
    c = r.get("counts", {})
    if c:
        out += [
            "",
            f"Counts: {c['escalation_labels']} escalation labels, "
            f"{c['escalations_proposed']} escalations proposed, "
            f"{c['policy_violations']} policy violations, "
            f"{c['auto_executed']} would auto-execute.",
        ]
    return out + [""]


def _cases(path: Path) -> list[dict]:
    f = path.with_name(path.stem + ".cases.jsonl")
    return [json.loads(ln) for ln in f.read_text(encoding="utf-8").splitlines() if ln]


def comparison(single: tuple[dict, Path], multi: tuple[dict, Path]) -> list[str]:
    from evals.metrics import paired_difference

    (rs, ps), (rm, pm) = single, multi
    cmp = paired_difference(_cases(ps), _cases(pm))
    kinds = {k: kind for k, _, kind in ROWS}
    names = {k: n for k, n, _ in ROWS}
    out = [
        f"## Comparison: multi-agent minus single agent, {rs['split']} split ({rs['model']})",
        "",
        f"Same split (hash `{rs['split_hash'][:16]}…`), {cmp['n_paired']} paired cases. "
        f"Single: `{ps.name}` ({rs['model']}); multi: `{pm.name}` ({rm['model']}). "
        "95% CI from a paired bootstrap (1,000 resamples of case ids). An interval that "
        "contains 0 means no difference was shown.",
        "",
    ]
    if rs["model"] != rm["model"]:
        out += ["> **Different models: not a like-for-like comparison.**", ""]
    out += ["| Metric | Single | Multi | Multi - single | 95% CI |", "|---|---|---|---|---|"]
    for k, v in cmp["metrics"].items():
        kind = kinds[k]
        out.append(
            f"| {names[k]} | {fmt(v['a'], kind)} | {fmt(v['b'], kind)} | "
            f"{fmt_diff(v['diff'], kind)} | {fmt_diff_ci(v['ci95'], kind)} |"
        )
    return out + [""]


def fmt_diff(d: float | None, kind: str) -> str:
    if d is None:
        return "n/a"
    if kind == "pct":
        return f"{d * 100:+.1f} pts"
    return ("+" if d >= 0 else "-") + fmt(abs(d), kind)


def fmt_diff_ci(ci: list[float] | None, kind: str) -> str:
    if not ci:
        return "n/a"
    return f"{fmt_diff(ci[0], kind)} – {fmt_diff(ci[1], kind)}"


def build_report(paths: list[Path]) -> str:
    out = [
        "# Eval report",
        "",
        "Generated by `make report` from the results files listed below. All cases are",
        "simulated exceptions. Only test-split numbers are reported results.",
        "",
    ]
    if not paths:
        return "\n".join(out + ["No results yet: not measured yet.", ""])
    loaded = [(json.loads(p.read_text(encoding="utf-8")), p) for p in paths]
    groups: dict[tuple, list] = {}
    for r, p in loaded:
        groups.setdefault(_group(r), []).append((r, p))
    for key in sorted(groups):
        runs = sorted(groups[key], key=lambda rp: rp[0]["variant"] != "single")
        for r, p in runs:
            out += section(r, p)
        by_variant = {r["variant"]: (r, p) for r, p in runs}
        if {"single", "multi"} <= by_variant.keys():
            s, m = by_variant["single"], by_variant["multi"]
            if s[0]["split_hash"] == m[0]["split_hash"]:
                out += comparison(s, m)
    out += judge_section()
    return "\n".join(out)


def judge_section(results_dir: Path = RESULTS_DIR) -> list[str]:
    """Rationale quality (secondary, LLM judge): newest test-split judge run per variant and
    the newest agreement file. Dev judge runs are development history, not results."""
    runs: dict[str, tuple[dict, Path]] = {}
    agreements = []
    for p in sorted(results_dir.glob("*.json")):
        r = json.loads(p.read_text(encoding="utf-8"))
        if r.get("kind") == "rationale_quality_judge" and r["split"] == "test":
            runs[r["variant"]] = (r, p)
        elif r.get("kind") == "rationale_quality_agreement":
            agreements.append((r, p))
    if not runs:
        return []
    out = [
        "## Rationale quality (secondary score, LLM judge)",
        "",
        "Grades only the written rationale, on three yes/no criteria (D19); the main metrics "
        "above are computed by code from the labels.",
        "",
        "| Variant | Agent model | Judge | Grounded | Justified | Consistent | Mean score (0-3) "
        "| n | Cost | Results file |",
        "|---|---|---|---|---|---|---|---|---|---|",
    ]
    for v in ("single", "multi"):
        if v not in runs:
            continue
        r, p = runs[v]
        m, ci = r["metrics"], r["ci95"]
        cells = [
            f"{fmt(m[f'{k}_rate'], 'pct')} [{fmt_ci(ci[f'{k}_rate'], 'pct')}]"
            for k in ("grounded", "justified", "consistent")
        ]
        out.append(
            f"| {v} | {r['agent_model']} | {r['judge_model']} | {' | '.join(cells)} "
            f"| {m['mean_score']:.2f} | {r['n']} | EUR {r['cost_eur']:.4f} | `{p.name}` |"
        )
    if agreements:
        a, p = agreements[-1]
        crit = ", ".join(
            f"{k} {a[k]['agreement']:.0%} (person yes {a[k]['human_yes']}, judge yes "
            f"{a[k]['judge_yes']})"
            for k in ("grounded", "justified", "consistent")
        )
        out += [
            "",
            f"Agreement with a person on {a['n']} cases (`{p.name}`): {crit}. Neither "
            "answered no on any of these cases, so this shows only that the judge does not "
            "flag clean rationales; kappa is undefined.",
        ]
        vs = a.get("vs_label_misses") or {}
        if vs:
            parts = [
                f"{v}: {len(x['misses_flagged'])} of {len(x['label_misses'])} label misses "
                f"flagged (judge flagged {len(x['judge_flagged'])} of {x['n_judged']})"
                for v, x in vs.items()
            ]
            out += [
                "",
                "Against the proposals the labels mark wrong: " + "; ".join(parts) + ". The "
                "judge is lenient: a high score does not show that the reasoning is sound.",
            ]
    return out + [""]


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("files", nargs="*", type=Path)
    ap.add_argument("--out", type=Path, default=RESULTS_DIR / "REPORT.md")
    args = ap.parse_args(argv)
    paths = args.files or latest_results()
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(build_report(paths), encoding="utf-8", newline="\n")
    print(f"wrote {args.out} ({len(paths)} results file(s))")
    return 0


if __name__ == "__main__":
    sys.exit(main())
