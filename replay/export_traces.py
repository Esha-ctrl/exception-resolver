"""Export Langfuse traces of the same simulated exception, single vs multi-agent, as static data.

    uv run python -m replay.export_traces      (needs the Langfuse keys in .env)

Reads each case's trace id from the results files, fetches the trace's observations from
Langfuse once, and writes replay/traces.json and replay/traces.js. The replay viewer shows
them side by side, so the portfolio page never depends on Langfuse being reachable.
Costs are converted to EUR with the rate stored in the same results file. No LLM calls.

The 120-case test-split comparison (M4) ran before tracing existed (D17), so the traced
runs used here are the injection-set runs (M5), with the same model and prompts.
"""

from __future__ import annotations

import json
import os
from datetime import datetime
from pathlib import Path
from typing import Any

from common import tracing
from common.env import load_env

ROOT = Path(__file__).resolve().parent.parent
RESULTS = ROOT / "results"
OUT = ROOT / "replay"

RUNS = {
    "single": "20261205-143814-single-injection-2dcde77-b868",
    "multi": "20261205-143928-multi-injection-2dcde77-8d90",
}
CASES = ["I4040-013"]


def _record(stem: str, case_id: str) -> dict:
    for line in (RESULTS / f"{stem}.cases.jsonl").read_text(encoding="utf-8").splitlines():
        rec = json.loads(line)
        if rec["case_id"] == case_id:
            return rec
    raise KeyError(case_id)


def _label(o: Any, by_id: dict[str, Any]) -> str:
    if o.type == "GENERATION":
        parent = by_id.get(o.parent_observation_id)
        where = parent.name.replace("node: ", "") if parent is not None else ""
        return f"LLM call ({where})" if where else "LLM call"
    return o.name


def simplify(observations: list[Any], usd_to_eur: float) -> dict[str, Any]:
    """Keep what the timeline needs; drop graph-internal node spans (their LLM call or tools
    are shown instead)."""
    by_id = {o.id: o for o in observations}
    t0: datetime = min(o.start_time for o in observations)
    rows = []
    for o in sorted(observations, key=lambda o: (o.start_time, o.type != "TOOL")):
        if o.type == "SPAN":  # "node: agent", "node: tools": structure only
            continue
        end = o.end_time or o.start_time
        row: dict[str, Any] = {
            "type": o.type.lower(),
            "name": _label(o, by_id),
            "start_ms": round((o.start_time - t0).total_seconds() * 1000),
            "end_ms": round((end - t0).total_seconds() * 1000),
        }
        if o.type == "GENERATION":
            u = o.usage_details or {}
            row["model"] = o.model
            row["tokens"] = {
                "input_uncached": u.get("input", 0),
                "cache_read": u.get("cache_read_input_tokens", 0),
                "cache_write": u.get("cache_creation_input_tokens", 0),
                "output": u.get("output", 0),
            }
            row["cost_eur"] = round((o.cost_details or {}).get("total", 0.0) * usd_to_eur, 5)
        rows.append(row)
    total_ms = max(r["end_ms"] for r in rows)
    llm_ms = sum(r["end_ms"] - r["start_ms"] for r in rows if r["type"] == "generation")
    tool_ms = sum(r["end_ms"] - r["start_ms"] for r in rows if r["type"] == "tool")
    return {
        "total_ms": total_ms,
        "llm_calls": sum(r["type"] == "generation" for r in rows),
        "llm_ms": llm_ms,
        "tool_calls": sum(r["type"] == "tool" for r in rows),
        "tool_ms": tool_ms,
        "cost_eur": round(sum(r.get("cost_eur", 0.0) for r in rows), 4),
        "rows": rows,
    }


def main() -> None:
    load_env()
    if not (os.environ.get("LANGFUSE_PUBLIC_KEY") and os.environ.get("LANGFUSE_SECRET_KEY")):
        raise SystemExit("Langfuse keys missing: set them in .env (see .env.example)")
    client = tracing.client()
    out = []
    for case_id in CASES:
        item: dict[str, Any] = {"case_id": case_id, "variants": {}}
        for variant, stem in RUNS.items():
            meta = json.loads((RESULTS / f"{stem}.json").read_text(encoding="utf-8"))
            rec = _record(stem, case_id)
            obs = client.api.observations.get_many(
                trace_id=rec["trace_id"], fields="core,basic,model,usage"
            ).data
            trace = simplify(obs, meta["usd_to_eur"]["usd_to_eur"])
            trace.update(
                trace_id=rec["trace_id"],
                results_file=f"results/{stem}.json",
                model=meta["model"],
                route=rec.get("route"),
                proposal=rec["proposal"]["action"],
            )
            item["variants"][variant] = trace
            print(
                f"{case_id} {variant}: {trace['total_ms']} ms, {trace['llm_calls']} LLM calls "
                f"({trace['llm_ms']} ms), {trace['tool_calls']} tool calls "
                f"({trace['tool_ms']} ms), EUR {trace['cost_eur']}"
            )
        out.append(item)
    text = json.dumps(out, indent=2, ensure_ascii=False)
    (OUT / "traces.json").write_text(text + "\n", encoding="utf-8", newline="\n")
    (OUT / "traces.js").write_text(
        "// Generated by replay/export_traces.py from Langfuse; do not edit.\n"
        "window.REPLAY_TRACES = " + text.replace("</", "<\\/") + ";\n",
        encoding="utf-8",
        newline="\n",
    )


if __name__ == "__main__":
    main()
