"""Approval API: inbox, proposal detail with ERP diff, approve / edit / reject, audit log.

Run: make api   (uvicorn on http://localhost:8000; the UI proxies /api to it)

Safety stays where it was: approving issues a single-use `human:<name>` approval token bound
to the exact (possibly edited) parameters, and the write runs through the executor MCP
server, which checks and consumes the token. An edited proposal is checked by the policy
engine again; a proposal that violates policy cannot be approved.
"""

from __future__ import annotations

from collections.abc import Callable, Iterator
from typing import Any

from fastapi import Depends, FastAPI, HTTPException
from langchain_mcp_adapters.tools import load_mcp_tools
from mcp.shared.memory import create_connected_server_and_client_session
from pydantic import BaseModel, Field, ValidationError

from api.diff import DRAFTS, EXECUTABLE, MANUAL, compute_diff
from appdb import store
from appdb.approvals import canonical_params, issue_approval
from common.env import load_env
from common.erp_factory import get_erp
from common.proposal import Action, ResolutionProposal
from erp.base import ERPAdapter
from mcp_server.server import build_server
from policy import evaluate

OPEN = ("pending_approval", "escalated", "execution_failed")


class Decision(BaseModel):
    reviewer: str = Field(min_length=1, max_length=80)
    reason: str = ""


class Approve(Decision):
    action: Action | None = None  # set to edit the action (e.g. resolve an escalation)
    params: dict[str, Any] | None = None  # set to edit the parameters


class Reject(Decision):
    reason: str = Field(min_length=3)


def _event(conn, event_id: int) -> dict[str, Any]:
    return conn.execute(
        "SELECT id, case_id, type, source, message, payload, status, created_at "
        "FROM exception_events WHERE id = %s",
        (event_id,),
    ).fetchone()


def _proposal_model(row: dict) -> ResolutionProposal:
    return ResolutionProposal(
        action=row["action"],
        params=row["params"],
        rationale=row["rationale"],
        evidence=row["evidence"],
    )


def _text(result: Any) -> Any:
    """MCP tools return content blocks; the reviewer needs the text in them."""
    if isinstance(result, list) and all(isinstance(b, dict) and "text" in b for b in result):
        return "\n".join(b["text"] for b in result)
    return result


def create_app(
    conn_factory: Callable[[], Any] = store.connect,
    erp_factory: Callable[[], ERPAdapter] = get_erp,
    close_connections: bool = True,
) -> FastAPI:
    """`close_connections=False` lets tests pass one shared connection."""
    load_env()
    app = FastAPI(title="Exception Resolver approval API")
    erp_holder: dict[str, ERPAdapter] = {}

    def erp() -> ERPAdapter:
        if "erp" not in erp_holder:
            erp_holder["erp"] = erp_factory()
        return erp_holder["erp"]

    def db() -> Iterator[Any]:
        c = conn_factory()
        try:
            yield c
        finally:
            if close_connections:
                c.close()

    DB = Depends(db)

    @app.get("/api/health")
    def health() -> dict:
        return {"ok": True}

    @app.get("/api/inbox")
    def inbox(all: bool = False, c=DB) -> list[dict]:
        where = "" if all else "WHERE p.status = ANY(%s)"
        rows = c.execute(
            f"""SELECT p.id, p.action, p.risk_tier, p.policy_ok, p.status, p.variant, p.model,
                       p.created_at, e.case_id, e.type, e.source, left(e.message, 160) AS excerpt
                FROM proposals p JOIN exception_events e ON e.id = p.event_id
                {where} ORDER BY p.id DESC LIMIT 200""",
            (list(OPEN),) if not all else (),
        ).fetchall()
        return rows

    @app.get("/api/proposals/{pid}")
    def detail(pid: int, c=DB) -> dict:
        row = store.get_proposal(c, pid)
        if row is None:
            raise HTTPException(404, "proposal not found")
        event = _event(c, row["event_id"])
        audit = c.execute(
            "SELECT ts, actor, step, detail FROM audit_log "
            "WHERE event_id = %s OR proposal_id = %s ORDER BY id",
            (row["event_id"], pid),
        ).fetchall()
        # Open: what would change, read live. Decided: the diff recorded when it ran, because
        # re-reading the ERP after the write would show the new value as "before".
        recorded = next(
            (a["detail"]["diff"] for a in reversed(audit) if "diff" in (a["detail"] or {})),
            None,
        )
        decided = row["status"] not in OPEN
        return {
            "proposal": row,
            "event": event,
            "diff": recorded if decided and recorded else compute_diff(_proposal_model(row), erp()),
            "diff_source": "recorded" if decided and recorded else "live",
            "executable": row["action"] in EXECUTABLE,
            "audit": audit,
        }

    @app.post("/api/proposals/{pid}/check")
    def check(pid: int, body: Approve, c=DB) -> dict:
        """Policy check and diff for an edited proposal, without deciding anything."""
        row = _open_row(c, pid)
        proposal = _edited(row, body)
        decision = evaluate(proposal, erp(), event=_event(c, row["event_id"]))
        return {"policy": decision.as_dict(), "diff": compute_diff(proposal, erp())}

    @app.post("/api/proposals/{pid}/approve")
    async def approve(pid: int, body: Approve, c=DB) -> dict:
        row = _open_row(c, pid)
        proposal = _edited(row, body)
        if proposal.action == "escalate":
            raise HTTPException(422, "choose a resolution to approve, or reject the escalation")
        event = _event(c, row["event_id"])
        decision = evaluate(proposal, erp(), event=event)
        if not decision.ok:
            raise HTTPException(422, {"message": "violates policy", "reasons": decision.reasons})
        actor = f"human:{body.reviewer.strip()}"
        edited = proposal.action != row["action"] or proposal.params != row["params"]
        if edited:
            store.update_proposal(
                c,
                pid,
                action=proposal.action,
                params=proposal.params,
                risk_tier=decision.tier,
                policy_ok=decision.ok,
                policy_reasons=decision.reasons,
            )
            store.audit(
                c,
                "proposal_edited",
                actor,
                event_id=row["event_id"],
                proposal_id=pid,
                detail={
                    "before": {"action": row["action"], "params": row["params"]},
                    "after": {"action": proposal.action, "params": proposal.params},
                    "policy": decision.as_dict(),
                },
            )
        store.audit(
            c,
            "approved",
            actor,
            event_id=row["event_id"],
            proposal_id=pid,
            detail={
                "reason": body.reason,
                "edited": edited,
                "tier": decision.tier,
                "diff": compute_diff(proposal, erp()),  # before the write runs
            },
        )
        if proposal.action in DRAFTS or proposal.action in MANUAL:
            status = "approved"
            result: Any = (
                "draft saved" if proposal.action in DRAFTS else "recorded; execute by hand in Odoo"
            )
        else:
            token = issue_approval(
                c,
                proposal_id=pid,
                action=proposal.action,
                params=proposal.params,
                risk_tier=decision.tier,
                issued_by=actor,
            )
            result = await _execute(c, proposal, token)
            failed = isinstance(result, str) and result.startswith("Error")
            status = "execution_failed" if failed else "executed"
        store.update_proposal(c, pid, status=status)
        store.audit(
            c,
            status,
            actor,
            event_id=row["event_id"],
            proposal_id=pid,
            detail={"result": str(result)[:500]},
        )
        return {"status": status, "result": result, "policy": decision.as_dict()}

    @app.post("/api/proposals/{pid}/reject")
    def reject(pid: int, body: Reject, c=DB) -> dict:
        row = _open_row(c, pid)
        store.update_proposal(c, pid, status="rejected")
        store.audit(
            c,
            "rejected",
            f"human:{body.reviewer.strip()}",
            event_id=row["event_id"],
            proposal_id=pid,
            detail={"reason": body.reason},
        )
        return {"status": "rejected"}

    @app.get("/api/audit")
    def audit_log(limit: int = 200, c=DB) -> list[dict]:
        return c.execute(
            """SELECT a.id, a.ts, a.actor, a.step, a.detail, a.proposal_id, e.case_id
               FROM audit_log a
               LEFT JOIN proposals p ON p.id = a.proposal_id
               LEFT JOIN exception_events e ON e.id = coalesce(a.event_id, p.event_id)
               ORDER BY a.id DESC LIMIT %s""",
            (min(limit, 1000),),
        ).fetchall()

    def _open_row(c, pid: int) -> dict:
        row = store.get_proposal(c, pid)
        if row is None:
            raise HTTPException(404, "proposal not found")
        if row["status"] not in OPEN:
            raise HTTPException(409, f"proposal is already {row['status']}")
        return row

    def _edited(row: dict, body: Approve) -> ResolutionProposal:
        try:
            proposal = ResolutionProposal(
                action=body.action or row["action"],
                params=row["params"] if body.params is None else body.params,
                rationale=row["rationale"],
                evidence=row["evidence"],
            )
        except ValidationError as exc:
            raise HTTPException(422, [e["msg"] for e in exc.errors()]) from exc
        if errors := proposal.params_errors():
            raise HTTPException(422, {"message": "invalid parameters", "reasons": errors})
        return proposal

    async def _execute(c, proposal: ResolutionProposal, token: str) -> Any:
        """Through the executor MCP server, which checks and consumes the token."""
        server = build_server("executor", erp(), conn_factory=lambda: c)
        async with create_connected_server_and_client_session(server) as session:
            tools = {t.name: t for t in await load_mcp_tools(session)}
            args = {**canonical_params(proposal.action, proposal.params), "approval_id": token}
            try:
                return _text(await tools[proposal.action].ainvoke(args))
            except Exception as exc:  # the MCP tool reports refusals as errors
                return f"Error: {exc}"

    return app


app = create_app()
