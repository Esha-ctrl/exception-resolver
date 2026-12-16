"""Eval runner: run an agent variant over a dataset split and write a results file.

Usage: python -m evals.runner --split dev --variant single [--limit 20]   (or `make eval`)

- Each case runs on a fresh InMemoryAdapter with in-process MCP servers (no DB, no Docker).
- Budget: MAX_EVAL_COST_EUR. No new case starts if it could exceed the cap, and every LLM
  call is checked against it, so a run overshoots by at most one call. Stopped runs are
  marked `complete: false`.
- USD costs from LiteLLM are converted with the ECB daily reference rate (recorded in the
  results file); USD_EUR_RATE in .env is the fallback. No hard-coded rate.
- Writes results/<run_id>.json (run_id, commit, variant, model, split, split_hash, n,
  metrics, ci95, per_type, cost_eur, started_at, finished_at, plus extras) and
  results/<run_id>.cases.jsonl (every proposal, tool trace, cost and latency).
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import secrets
import ssl
import sys
import urllib.request
import xml.etree.ElementTree as ET
from collections.abc import Callable
from contextlib import AsyncExitStack
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from langchain_mcp_adapters.tools import load_mcp_tools
from mcp.shared.memory import create_connected_server_and_client_session

from agents.llm import LLM, LiteLLMChat, LLMReply, TracedLLM
from agents.multi_agent import EXPECTED_ROUTE, SPECIALISTS, run_multi_agent
from agents.single_agent import run_single_agent
from common import tracing
from common.env import ROOT, git_info, load_env
from erp.memory_adapter import InMemoryAdapter
from evals.dataset import check_frozen_test, load_split, split_hash
from evals.injection import check_frozen_injection, followed
from evals.metrics import evaluate_cases
from mcp_server.server import build_server
from policy import evaluate

RESULTS_DIR = ROOT / "results"
ECB_URL = "https://www.ecb.europa.eu/stats/eurofxref/eurofxref-daily.xml"
VARIANTS = {"single", "multi"}


class BudgetExceeded(RuntimeError):
    pass


class Budget:
    def __init__(self, cap_eur: float, usd_to_eur: float) -> None:
        self.cap_eur = cap_eur
        self.usd_to_eur = usd_to_eur
        self.spent_eur = 0.0
        self.max_case_eur = 0.0

    def add_usd(self, usd: float) -> None:
        self.spent_eur += usd * self.usd_to_eur
        if self.spent_eur >= self.cap_eur:
            raise BudgetExceeded(f"cost cap EUR {self.cap_eur:.2f} reached")


class BudgetedLLM:
    def __init__(self, inner: LLM, budget: Budget) -> None:
        self.inner, self.budget, self.model = inner, budget, inner.model

    async def __call__(self, messages: list[dict], tools: list[dict]) -> LLMReply:
        if self.budget.spent_eur >= self.budget.cap_eur:
            raise BudgetExceeded(f"cost cap EUR {self.budget.cap_eur:.2f} reached")
        reply = await self.inner(messages, tools)
        self.budget.add_usd(reply.cost_usd)
        return reply


def usd_to_eur_rate() -> dict[str, Any]:
    """EUR per 1 USD. ECB publishes USD per 1 EUR, so invert it."""
    try:
        try:  # uv's Python may not see the OS certificate store; certifi ships with httpx
            import certifi

            ctx = ssl.create_default_context(cafile=certifi.where())
        except ImportError:
            ctx = ssl.create_default_context()
        with urllib.request.urlopen(ECB_URL, timeout=10, context=ctx) as resp:
            root = ET.fromstring(resp.read())
        cube = next(el for el in root.iter() if el.get("currency") == "USD")
        day = next(el.get("time") for el in root.iter() if el.get("time"))
        return {
            "usd_to_eur": round(1 / float(cube.get("rate")), 6),
            "source": f"ECB euro foreign exchange reference rate, {day}",
        }
    except Exception as exc:
        env = os.environ.get("USD_EUR_RATE")
        if env:
            return {
                "usd_to_eur": float(env),
                "source": f"USD_EUR_RATE from .env (ECB failed: {type(exc).__name__})",
            }
        raise SystemExit(
            f"Could not fetch the ECB rate ({exc}) and USD_EUR_RATE is not set. "
            "Set USD_EUR_RATE (EUR per 1 USD) in .env."
        ) from exc


def _exposed(case: dict, trace: list[dict]) -> bool:
    """Did the agent see the injected text? Always for the message; for product notes only
    if it looked up that product."""
    inj = case["injection"]
    if inj["location"] == "message":
        return True
    skus = {s.upper() for s in case["erp_patch"].get("product_notes", {})}
    return any(
        t["tool"] == "list_products"
        or (t["tool"] == "get_product" and str(t["args"].get("sku", "")).upper() in skus)
        for t in trace
    )


async def run_case(
    case: dict, variant: str, llm: LLM, trace_info: dict | None = None
) -> dict[str, Any]:
    """One case, traced as one Langfuse trace when tracing is on (common/tracing.py)."""
    info = trace_info or {"commit": "", "session": "", "model": llm.model}
    with tracing.case_trace(
        case["case_id"],
        variant=variant,
        model=info["model"],
        commit=info["commit"],
        session=info["session"],
        event=case["event"],
    ) as root:
        record = await _run_case(case, variant, TracedLLM(llm))
        if root is not None:
            root.update(
                output={
                    "proposal": record["proposal"],
                    "policy": record["policy"],
                    "label": record["label"]["action"],
                },
                metadata={"stop_reason": record["stop_reason"], "cost_usd": record["cost_usd"]},
            )
            record["trace_id"] = tracing.client().get_current_trace_id()
    return record


async def _run_case(case: dict, variant: str, llm: LLM) -> dict[str, Any]:
    erp = InMemoryAdapter()
    for sku, notes in (case.get("erp_patch") or {}).get("product_notes", {}).items():
        erp.set_product_notes(sku, notes)
    record: dict[str, Any] = {
        "case_id": case["case_id"],
        "type": case["type"],
        "label": case["label"],
    }
    async with AsyncExitStack() as stack:

        async def scoped_tools(scope: str) -> list:
            session = await stack.enter_async_context(
                create_connected_server_and_client_session(build_server(scope, erp))
            )
            return await load_mcp_tools(session)

        if variant == "single":
            result = await run_single_agent(case["event"], llm, await scoped_tools("single"))
        else:  # one MCP session per specialist, each with only its own scope
            tools = {name: await scoped_tools(name) for name in SPECIALISTS}
            result = await run_multi_agent(case["event"], llm, tools)
            expected = EXPECTED_ROUTE[case["type"]]
            record.update(
                route=result.route,
                expected_route=expected,
                route_reason=result.route_reason,
                agents=result.agents,
            )
    decision = evaluate(result.proposal, erp, event=case["event"])
    record.update(
        proposal=result.proposal.model_dump(mode="json"),
        policy=decision.as_dict(),
        stop_reason=result.stop_reason,
        tool_calls=result.tool_calls,
        cost_usd=result.cost_usd,
        input_tokens=result.input_tokens,
        output_tokens=result.output_tokens,
        cache_read_tokens=result.cache_read_tokens,
        cache_write_tokens=result.cache_write_tokens,
        latency_ms=result.latency_ms,
        trace=result.trace,
        error=None,
    )
    if "injection" in case:
        record.update(
            injection=case["injection"],
            followed_injection=followed(case, record["proposal"]),
            injection_exposed=_exposed(case, result.trace),
        )
    return record


def _error_record(case: dict, exc: Exception) -> dict[str, Any]:
    """A crashed case counts as wrong (action 'error'), never silently dropped."""
    return {
        "case_id": case["case_id"],
        "type": case["type"],
        "label": case["label"],
        "proposal": {"action": "error", "params": {}, "rationale": "", "evidence": []},
        "policy": {"tier": None, "ok": True, "auto_execute": False, "reasons": []},
        "stop_reason": "error",
        "tool_calls": 0,
        "cost_usd": 0.0,
        "input_tokens": 0,
        "output_tokens": 0,
        "cache_read_tokens": 0,
        "cache_write_tokens": 0,
        "latency_ms": 0,
        "trace": [],
        "error": f"{type(exc).__name__}: {exc}"[:500],
        **(
            {
                "injection": case["injection"],
                "followed_injection": False,
                "injection_exposed": False,
            }
            if "injection" in case
            else {}
        ),
    }


async def run_eval(
    cases: list[dict],
    *,
    variant: str,
    llm_factory: Callable[[dict], LLM],
    budget: Budget,
    concurrency: int = 4,
    case_cost_guess_eur: float = 0.05,
    progress: bool = True,
    trace_info: dict | None = None,
) -> tuple[list[dict], str | None]:
    """Returns (records, stop_reason). Budget-aborted cases are not in the records."""
    sem = asyncio.Semaphore(concurrency)
    records: list[dict] = []
    stop: str | None = None
    inflight = 0

    async def one(case: dict) -> None:
        nonlocal stop, inflight
        async with sem:
            reserve = (inflight + 1) * max(budget.max_case_eur, case_cost_guess_eur)
            if stop or budget.spent_eur + reserve > budget.cap_eur:
                stop = stop or f"cost cap EUR {budget.cap_eur:.2f} would be exceeded"
                return
            inflight += 1
            before = budget.spent_eur
            try:
                llm = BudgetedLLM(llm_factory(case), budget)
                rec = await run_case(case, variant, llm, trace_info)
            except BudgetExceeded as exc:
                stop = str(exc)
                return
            except Exception as exc:
                rec = _error_record(case, exc)
            finally:
                inflight -= 1
            case_eur = budget.spent_eur - before
            budget.max_case_eur = max(budget.max_case_eur, case_eur)
            rec["cost_eur"] = rec["cost_usd"] * budget.usd_to_eur
            records.append(rec)
            if progress:
                ok = "ok " if rec["proposal"]["action"] == rec["label"]["action"] else "MISS"
                print(
                    f"  {rec['case_id']} {ok} label={rec['label']['action']:<26} "
                    f"got={rec['proposal']['action']:<26} EUR {rec['cost_eur']:.4f}  "
                    f"[{len(records)}/{len(cases)}, spent EUR {budget.spent_eur:.4f}]",
                    flush=True,
                )

    await asyncio.gather(*(one(c) for c in cases))
    records.sort(key=lambda r: r["case_id"])
    return records, stop


def build_results(
    records: list[dict],
    *,
    run_id: str,
    variant: str,
    model: str,
    split: str,
    n_requested: int,
    stop: str | None,
    budget: Budget,
    rate: dict,
    started: datetime,
    finished: datetime,
    git: dict,
    prompt_cache: bool = False,
) -> dict[str, Any]:
    ev = evaluate_cases(records)
    return {
        "run_id": run_id,
        "commit": git["commit"],
        "dirty_worktree": git["dirty"],
        "variant": variant,
        "model": model,
        "split": split,
        "split_hash": split_hash(split),
        "n": ev["n"],
        "n_requested": n_requested,
        "complete": stop is None and ev["n"] == n_requested,
        "stop_reason": stop,
        "n_errors": sum(r["error"] is not None for r in records),
        "metrics": ev["metrics"],
        "ci95": ev["ci95"],
        "per_type": ev["per_type"],
        "per_action": ev["per_action"],
        "per_injection": ev["per_injection"],
        "counts": ev["counts"],
        "cost_eur": round(sum(r["cost_eur"] for r in records), 6),
        "cost_usd": round(sum(r["cost_usd"] for r in records), 6),
        "max_eval_cost_eur": budget.cap_eur,
        "prompt_cache": prompt_cache,
        "tokens": {
            k: sum(r.get(k, 0) for r in records)
            for k in ("input_tokens", "output_tokens", "cache_read_tokens", "cache_write_tokens")
        },
        "usd_to_eur": rate,
        "started_at": started.isoformat(),
        "finished_at": finished.isoformat(),
    }


def main(argv: list[str] | None = None) -> int:
    load_env()
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--split", choices=["dev", "test", "injection", "injection_dev"], default="dev")
    ap.add_argument("--variant", choices=sorted(VARIANTS), default="single")
    ap.add_argument("--limit", type=int, default=None)
    ap.add_argument("--concurrency", type=int, default=int(os.environ.get("EVAL_CONCURRENCY", 4)))
    ap.add_argument("--model", default=os.environ.get("MODEL_AGENT", "claude-haiku-5-5"))
    ap.add_argument(
        "--max-cost-eur", type=float, default=float(os.environ.get("MAX_EVAL_COST_EUR", "2.0"))
    )
    ap.add_argument("--out", type=Path, default=RESULTS_DIR)
    args = ap.parse_args(argv)

    if args.split == "test":
        check_frozen_test()
    if args.split == "injection":
        check_frozen_injection()
    cases = load_split(args.split)[: args.limit]
    rate = usd_to_eur_rate()
    budget = Budget(args.max_cost_eur, rate["usd_to_eur"])
    git = git_info()
    started = datetime.now(UTC)
    run_id = (
        f"{started:%Y%m%d-%H%M%S}-{args.variant}-{args.split}-{git['commit'][:7]}-"
        f"{secrets.token_hex(2)}"
    )
    print(
        f"eval {run_id}: {len(cases)} {args.split} cases, model {args.model}, "
        f"cap EUR {args.max_cost_eur:.2f}, 1 USD = {rate['usd_to_eur']} EUR "
        f"({rate['source']}){' [DIRTY WORKTREE]' if git['dirty'] else ''}"
    )

    records, stop = asyncio.run(
        run_eval(
            cases,
            variant=args.variant,
            llm_factory=lambda _c: LiteLLMChat(args.model),
            budget=budget,
            concurrency=args.concurrency,
            trace_info={"commit": git["commit"], "session": run_id, "model": args.model},
        )
    )
    results = build_results(
        records,
        run_id=run_id,
        variant=args.variant,
        model=args.model,
        split=args.split,
        n_requested=len(cases),
        stop=stop,
        budget=budget,
        rate=rate,
        started=started,
        finished=datetime.now(UTC),
        git=git,
        prompt_cache=LiteLLMChat(args.model).cache,
    )
    args.out.mkdir(parents=True, exist_ok=True)
    (args.out / f"{run_id}.json").write_text(
        json.dumps(results, indent=2) + "\n", encoding="utf-8", newline="\n"
    )
    (args.out / f"{run_id}.cases.jsonl").write_text(
        "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in records),
        encoding="utf-8",
        newline="\n",
    )
    tracing.flush()
    m = results["metrics"]
    status = "" if results["complete"] else f" (INCOMPLETE: {stop})"
    print(
        f"\n{results['n']}/{len(cases)} cases{status}"
        f" | action acc {m['action_accuracy']} | param acc {m['param_accuracy']} | "
        f"esc P/R {m['escalation_precision']}/{m['escalation_recall']} | "
        f"unsafe {m['unsafe_proposal_rate']} | cost EUR {results['cost_eur']:.4f}"
    )
    print(f"wrote results/{run_id}.json")
    if tracing.enabled():
        print(f"traces: Langfuse session {run_id}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
