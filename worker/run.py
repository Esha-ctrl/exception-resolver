"""Worker: take pending exceptions, run the agent, check policy, execute or queue, audit.

Per event:
  claim -> agent (read-only MCP tools) -> proposal -> policy check ->
    escalate              -> status escalated (to a person)
    draft (Tier 0, ok)    -> saved as auto_executed (no ERP write)
    Tier 0/1 write, ok    -> policy issues a token -> executor MCP tool -> auto_executed
    anything else         -> pending_approval (to a person)
Every step is written to audit_log.

Usage: python -m worker.run [--max N]   (or `make worker`)
"""

from __future__ import annotations

import argparse
import asyncio
import os
import sys
from contextlib import AsyncExitStack
from datetime import UTC, datetime
from typing import Any

from langchain_mcp_adapters.client import MultiServerMCPClient
from langchain_mcp_adapters.tools import load_mcp_tools

from agents.llm import LLM, LiteLLMChat, TracedLLM
from agents.multi_agent import SPECIALISTS, run_multi_agent
from agents.single_agent import run_single_agent
from api.diff import compute_diff
from appdb import store
from appdb.approvals import canonical_params, issue_approval
from common import tracing
from common.env import git_info, load_env
from common.erp_factory import get_erp
from erp.base import ERPAdapter
from policy import evaluate

DRAFT_ACTIONS = {"draft_customer_notice", "draft_decline"}


def _server(scope: str) -> dict[str, Any]:
    return {
        "transport": "stdio",
        "command": sys.executable,
        "args": ["-m", "mcp_server.server", "--scope", scope],
        "env": dict(os.environ),
    }


async def process_event(
    event: dict,
    *,
    conn,
    erp: ERPAdapter,
    llm: LLM,
    agent_tools: list | dict[str, list],
    executor_tools: dict,
) -> dict:
    """agent_tools: a list runs the single agent; a dict of specialist -> tools runs the
    multi-agent variant (supervisor + specialists)."""
    eid = event["id"]
    store.audit(conn, "event_claimed", "worker", event_id=eid, detail={"case_id": event["case_id"]})

    if isinstance(agent_tools, dict):
        result = await run_multi_agent(event, llm, agent_tools)
    else:
        result = await run_single_agent(event, llm, agent_tools)
    p = result.proposal
    variant = "multi" if isinstance(agent_tools, dict) else "single"
    store.audit(
        conn,
        "agent_finished",
        "agent",
        event_id=eid,
        detail={
            "stop_reason": result.stop_reason,
            "tool_calls": result.tool_calls,
            "trace": result.trace,
            "cost_usd": round(result.cost_usd, 6),
            "latency_ms": result.latency_ms,
            "model": llm.model,
            "variant": variant,
            "route": getattr(result, "route", None),
        },
    )

    pid = store.insert_proposal(
        conn,
        event_id=eid,
        variant=variant,
        model=llm.model,
        action=p.action,
        params=p.params,
        rationale=p.rationale,
        evidence=p.evidence,
        cost_usd=result.cost_usd,
        latency_ms=result.latency_ms,
        tool_calls=result.tool_calls,
    )
    store.audit(
        conn,
        "proposal_created",
        "agent",
        event_id=eid,
        proposal_id=pid,
        detail={"action": p.action, "params": p.params, "evidence": p.evidence},
    )

    decision = evaluate(p, erp, event=event)
    store.update_proposal(
        conn, pid, risk_tier=decision.tier, policy_ok=decision.ok, policy_reasons=decision.reasons
    )
    store.audit(
        conn, "policy_checked", "policy", event_id=eid, proposal_id=pid, detail=decision.as_dict()
    )

    if p.action == "escalate":
        status = "escalated"
        store.audit(
            conn,
            "routed_to_human",
            "worker",
            event_id=eid,
            proposal_id=pid,
            detail={"why": "agent escalated"},
        )
    elif not decision.auto_execute:
        status = "pending_approval"
        store.audit(
            conn,
            "routed_to_human",
            "worker",
            event_id=eid,
            proposal_id=pid,
            detail={"why": decision.reasons or [f"tier {decision.tier}"]},
        )
    elif p.action in DRAFT_ACTIONS:
        status = "auto_executed"
        store.audit(
            conn,
            "draft_saved",
            "worker",
            event_id=eid,
            proposal_id=pid,
            detail={"action": p.action, "diff": compute_diff(p, erp)},
        )
    else:
        token = issue_approval(
            conn,
            proposal_id=pid,
            action=p.action,
            params=p.params,
            risk_tier=decision.tier,
            issued_by="policy",
        )
        args = {**canonical_params(p.action, p.params), "approval_id": token}
        diff = compute_diff(p, erp)  # before the write, so "before" is what was there
        out = await executor_tools[p.action].ainvoke(args)
        text = out if isinstance(out, str) else str(out)
        failed = "Error" in text[:200]
        status = "execution_failed" if failed else "auto_executed"
        store.audit(
            conn,
            "auto_executed" if not failed else "execution_failed",
            "worker",
            event_id=eid,
            proposal_id=pid,
            detail={"result": text[:500], "diff": diff},
        )

    store.update_proposal(conn, pid, status=status)
    return {
        "case_id": event["case_id"],
        "action": p.action,
        "tier": decision.tier,
        "ok": decision.ok,
        "status": status,
        "cost_usd": result.cost_usd,
        "tool_calls": result.tool_calls,
        "latency_ms": result.latency_ms,
    }


async def run(
    max_events: int | None = None, llm: LLM | None = None, variant: str = "single"
) -> list[dict]:
    conn = store.connect()
    store.init_schema(conn)
    erp = get_erp()
    llm = llm or LiteLLMChat()
    agent_scopes = ["single"] if variant == "single" else list(SPECIALISTS)
    client = MultiServerMCPClient(
        {**{s: _server(s) for s in agent_scopes}, "executor": _server("executor")}
    )
    commit = git_info()["commit"]
    session = f"worker-{datetime.now(UTC):%Y%m%d-%H%M%S}-{variant}"
    done: list[dict] = []
    async with AsyncExitStack() as stack:
        scoped = {
            s: await load_mcp_tools(await stack.enter_async_context(client.session(s)))
            for s in agent_scopes
        }
        agent_tools = scoped["single"] if variant == "single" else scoped
        exec_session = await stack.enter_async_context(client.session("executor"))
        executor_tools = {t.name: t for t in await load_mcp_tools(exec_session)}
        while max_events is None or len(done) < max_events:
            event = store.claim_next_event(conn)
            if event is None:
                break
            try:
                with tracing.case_trace(
                    event["case_id"],
                    variant=variant,
                    model=llm.model,
                    commit=commit,
                    session=session,
                    event={k: event[k] for k in ("case_id", "type", "source", "message")},
                ) as root:
                    row = await process_event(
                        event,
                        conn=conn,
                        erp=erp,
                        llm=TracedLLM(llm),
                        agent_tools=agent_tools,
                        executor_tools=executor_tools,
                    )
                    if root is not None:
                        root.update(output=row)
                store.set_event_status(conn, event["id"], "done")
            except Exception as exc:  # keep going; the failure is audited
                store.set_event_status(conn, event["id"], "failed")
                store.audit(
                    conn,
                    "event_failed",
                    "worker",
                    event_id=event["id"],
                    detail={"error": f"{type(exc).__name__}: {exc}"[:1000]},
                )
                row = {
                    "case_id": event["case_id"],
                    "action": "-",
                    "tier": "-",
                    "ok": "-",
                    "status": f"failed: {type(exc).__name__}",
                    "cost_usd": 0.0,
                    "tool_calls": 0,
                    "latency_ms": 0,
                }
            done.append(row)
            print(
                f"{row['case_id']:<9} {row['action']:<26} tier {row['tier']!s:<2} "
                f"policy_ok {row['ok']!s:<5} -> {row['status']:<17} "
                f"tools {row['tool_calls']:>2}  ${row['cost_usd']:.4f}  {row['latency_ms']} ms",
                flush=True,
            )
    conn.close()
    tracing.flush()
    return done


def main(argv: list[str] | None = None) -> int:
    load_env()
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--max", type=int, default=None, help="process at most N events")
    ap.add_argument("--variant", choices=["single", "multi"], default="single")
    args = ap.parse_args(argv)
    rows = asyncio.run(run(args.max, variant=args.variant))
    total = sum(r["cost_usd"] for r in rows)
    print(
        f"processed {len(rows)} events, total LLM cost ${total:.4f} "
        f"(model {os.environ.get('MODEL_AGENT', 'claude-haiku-5-5')})"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
