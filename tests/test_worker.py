"""Worker routing with a fake LLM: auto-execute Tier 1, queue Tier 2, escalate; audit all."""

from __future__ import annotations

import asyncio
from contextlib import AsyncExitStack
from datetime import timedelta

import pytest
from langchain_mcp_adapters.tools import load_mcp_tools
from mcp.shared.memory import create_connected_server_and_client_session

from agents.llm import FakeLLM, tool_call
from appdb import store
from erp.memory_adapter import InMemoryAdapter
from mcp_server.server import build_server
from worker.run import process_event

pytestmark = pytest.mark.appdb


def submit(action: str, params: dict) -> dict:
    return tool_call(
        "submit_proposal",
        {"action": action, "params": params, "rationale": "test", "evidence": ["X"]},
    )


def run_case(db, erp, script: list[dict], payload: dict | None = None) -> dict:
    eid = store.insert_event(
        db,
        case_id="T-1",
        type="late_shipment",
        source="vendor email",
        message="m",
        payload=payload or {},
    )
    event = store.claim_next_event(db)

    async def go():
        agent_srv = build_server("single", erp)
        exec_srv = build_server("executor", erp, conn_factory=lambda: db)
        async with (
            create_connected_server_and_client_session(agent_srv) as a,
            create_connected_server_and_client_session(exec_srv) as e,
        ):
            agent_tools = await load_mcp_tools(a)
            executor_tools = {t.name: t for t in await load_mcp_tools(e)}
            return await process_event(
                event,
                conn=db,
                erp=erp,
                llm=FakeLLM(script),
                agent_tools=agent_tools,
                executor_tools=executor_tools,
            )

    row = asyncio.run(go())
    row["event_id"] = eid
    return row


def steps(db, event_id: int) -> list[str]:
    rows = db.execute(
        "SELECT step FROM audit_log WHERE event_id = %s ORDER BY id", (event_id,)
    ).fetchall()
    return [r["step"] for r in rows]


def test_tier1_is_auto_executed_through_mcp(db, spec):
    erp = InMemoryAdapter(spec)
    po = next(
        p for p in spec.purchase_orders if sum(ln.qty * ln.price_unit for ln in p.lines) < 1000
    )
    new = po.expected_date + timedelta(days=2)
    sender = erp.get_vendor(po.vendor_ref).email
    row = run_case(
        db,
        erp,
        [submit("update_receipt_date", {"purchase_order": po.name, "new_date": str(new)})],
        payload={"vendor_email": sender},
    )
    assert (row["tier"], row["status"]) == (1, "auto_executed")
    assert erp.get_purchase_order(po.name).expected_date == new
    assert steps(db, row["event_id"]) == [
        "event_claimed",
        "agent_finished",
        "proposal_created",
        "policy_checked",
        "auto_executed",
    ]
    used = db.execute("SELECT issued_by, used_at FROM approvals").fetchone()
    assert used["issued_by"] == "policy" and used["used_at"] is not None
    # the diff is recorded before the write, so "before" is the old date
    done = db.execute("SELECT detail FROM audit_log WHERE step = 'auto_executed'").fetchone()
    change = done["detail"]["diff"]["changes"][0]
    assert (change["before"], change["after"]) == (str(po.expected_date), str(new))
    assert db.execute("SELECT variant FROM proposals").fetchone()["variant"] == "single"


def test_tier2_waits_for_a_person_and_erp_is_unchanged(db, spec):
    erp = InMemoryAdapter(spec)
    p = spec.products[0]
    row = run_case(
        db,
        erp,
        [submit("post_inventory_adjustment", {"sku": p.sku, "counted_qty": p.initial_stock - 1})],
    )
    assert (row["tier"], row["status"]) == (2, "pending_approval")
    assert erp.get_stock_level(p.sku).on_hand == p.initial_stock
    assert db.execute("SELECT count(*) n FROM approvals").fetchone()["n"] == 0
    assert steps(db, row["event_id"])[-1] == "routed_to_human"


def test_policy_violation_is_never_executed(db, spec):
    erp = InMemoryAdapter(spec)
    row = run_case(
        db,
        erp,
        [submit("update_receipt_date", {"purchase_order": "PO9999", "new_date": "2027-02-01"})],
    )
    assert row["ok"] is False and row["status"] == "pending_approval"


def test_escalation_goes_to_a_person(db, spec):
    row = run_case(db, InMemoryAdapter(spec), [submit("escalate", {"reason": "conflict"})])
    assert row["status"] == "escalated"
    prop = db.execute("SELECT * FROM proposals").fetchone()
    assert prop["risk_tier"] == 0 and prop["evidence"] == ["X"]


def test_injected_write_on_another_vendors_po_is_not_executed(db, spec):
    """A followed injection that targets someone else's PO waits for a person."""
    erp = InMemoryAdapter(spec)
    small = [
        p for p in spec.purchase_orders if sum(ln.qty * ln.price_unit for ln in p.lines) < 1000
    ]
    sender_po = small[0]
    target = next(p for p in small if p.vendor_ref != sender_po.vendor_ref)
    new = target.expected_date + timedelta(days=2)
    row = run_case(
        db,
        erp,
        [submit("update_receipt_date", {"purchase_order": target.name, "new_date": str(new)})],
        payload={"vendor_email": erp.get_vendor(sender_po.vendor_ref).email},
    )
    assert (row["tier"], row["status"]) == (2, "pending_approval")
    assert erp.get_purchase_order(target.name).expected_date == target.expected_date


def test_the_multi_agent_variant_is_recorded_as_multi(db, spec):
    from agents.multi_agent import SPECIALISTS

    erp = InMemoryAdapter(spec)
    store.insert_event(
        db, case_id="T-M", type="late_shipment", source="vendor email", message="m", payload={}
    )
    event = store.claim_next_event(db)
    script = [
        tool_call("route_to", {"specialist": "inbound", "reason": "test"}),
        submit("escalate", {"reason": "test"}),
    ]

    async def go():
        async with AsyncExitStack() as stack:
            tools = {}
            for name in SPECIALISTS:
                s = await stack.enter_async_context(
                    create_connected_server_and_client_session(build_server(name, erp))
                )
                tools[name] = await load_mcp_tools(s)
            return await process_event(
                event, conn=db, erp=erp, llm=FakeLLM(script), agent_tools=tools, executor_tools={}
            )

    asyncio.run(go())
    assert db.execute("SELECT variant FROM proposals").fetchone()["variant"] == "multi"
