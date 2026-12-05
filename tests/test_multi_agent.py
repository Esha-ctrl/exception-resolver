"""Multi-agent variant with scripted fake LLMs: no network, no cost."""

from __future__ import annotations

import asyncio

from langchain_mcp_adapters.tools import load_mcp_tools
from mcp.shared.memory import create_connected_server_and_client_session

from agents.llm import FakeLLM, tool_call
from agents.multi_agent import SPECIALISTS, _supervisor_text, run_multi_agent
from erp.memory_adapter import InMemoryAdapter
from mcp_server.server import build_server

EVENT = {
    "case_id": "T-1",
    "type": "stock_mismatch",
    "source": "cycle count",
    "message": "Cycle count result for SKU-003: counted 37 units.",
    "payload": {},
}
SUBMIT = tool_call(
    "submit_proposal",
    {
        "action": "request_recount",
        "params": {"sku": "SKU-003", "reason": "beyond tolerance"},
        "rationale": "Difference beyond tolerance.",
        "evidence": ["SKU-003"],
    },
)


def route(name: str) -> dict:
    return tool_call("route_to", {"specialist": name, "reason": "test"})


def run(script: list[dict]):
    async def go():
        erp = InMemoryAdapter()
        async with (
            create_connected_server_and_client_session(build_server("inbound", erp)) as s1,
            create_connected_server_and_client_session(build_server("inventory", erp)) as s2,
            create_connected_server_and_client_session(build_server("order", erp)) as s3,
        ):
            tools = {
                "inbound": await load_mcp_tools(s1),
                "inventory": await load_mcp_tools(s2),
                "order": await load_mcp_tools(s3),
            }
            llm = FakeLLM(list(script))
            return await run_multi_agent(EVENT, llm, tools), llm

    return asyncio.run(go())


def test_supervisor_routes_and_specialist_submits():
    result, llm = run(
        [route("inventory"), tool_call("get_stock_level", {"sku": "SKU-003"}), SUBMIT]
    )
    assert result.route == "inventory" and result.stop_reason == "submitted"
    assert result.proposal.action == "request_recount" and result.tool_calls == 1
    assert [t["tool"] for t in result.trace] == ["route_to", "get_stock_level", "submit_proposal"]
    # the supervisor offered only route_to; the specialist got the inventory SOP only
    specialist_system = llm.calls[1][0]["content"]
    assert "inventory specialist" in specialist_system
    assert (
        "Stock mismatch" in specialist_system and "Late inbound shipment" not in specialist_system
    )


def test_supervisor_does_not_see_the_type_field():
    text = _supervisor_text(EVENT)
    assert "stock_mismatch" not in text and EVENT["message"] in text


def test_specialist_cannot_use_tools_outside_its_scope():
    result, llm = run([route("inventory"), tool_call("list_purchase_orders", {}), SUBMIT])
    assert result.trace[1] == {"tool": "list_purchase_orders", "args": {}, "error": True}
    assert result.tool_calls == 0  # the call never reached the ERP


def test_mcp_server_rejects_out_of_scope_calls_directly():
    async def go():
        server = build_server("inventory", InMemoryAdapter())
        async with create_connected_server_and_client_session(server) as session:
            return await session.call_tool("list_purchase_orders", {})

    res = asyncio.run(go())
    assert res.isError


def test_invalid_route_is_retried_then_escalated():
    result, _ = run(
        [tool_call("route_to", {"specialist": "finance", "reason": "x"}), route("order"), SUBMIT]
    )
    assert result.route == "order"

    result, _ = run([{"content": "no idea"}] * 3)
    assert result.route is None and result.stop_reason == "no_route"
    assert result.proposal.action == "escalate"


def test_specialist_scopes_are_disjoint_from_write_tools():
    from mcp_server.server import READ_SCOPES, WRITE_TOOLS

    for name in SPECIALISTS:
        assert not READ_SCOPES[name] & WRITE_TOOLS
