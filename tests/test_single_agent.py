"""Single-agent graph with a scripted fake LLM: no network, no cost."""

from __future__ import annotations

import asyncio

from langchain_mcp_adapters.tools import load_mcp_tools
from mcp.shared.memory import create_connected_server_and_client_session

from agents.llm import FakeLLM, tool_call
from agents.single_agent import run_single_agent
from erp.memory_adapter import InMemoryAdapter
from mcp_server.server import build_server

EVENT = {
    "case_id": "T-1",
    "type": "stock_mismatch",
    "source": "cycle count",
    "message": "Cycle count result for SKU-003: counted 37 units.",
    "payload": {},
}


def run(script: list[dict], max_tool_calls: int = 20):
    async def go():
        server = build_server("single", InMemoryAdapter())
        async with create_connected_server_and_client_session(server) as session:
            tools = await load_mcp_tools(session)
            llm = FakeLLM(list(script))
            result = await run_single_agent(EVENT, llm, tools, max_tool_calls=max_tool_calls)
            return result, llm

    return asyncio.run(go())


def test_investigates_then_submits():
    result, llm = run(
        [
            tool_call("get_stock_level", {"sku": "SKU-003"}),
            tool_call("get_product", {"sku": "SKU-003"}),
            tool_call(
                "submit_proposal",
                {
                    "action": "request_recount",
                    "params": {"sku": "SKU-003", "reason": "beyond tol"},
                    "rationale": "Difference beyond tolerance.",
                    "evidence": ["SKU-003"],
                },
            ),
        ]
    )
    assert result.stop_reason == "submitted"
    assert result.proposal.action == "request_recount"
    assert result.tool_calls == 2
    assert [t["tool"] for t in result.trace] == [
        "get_stock_level",
        "get_product",
        "submit_proposal",
    ]
    # the tool result really came from the ERP through MCP
    tool_msgs = [m for m in llm.calls[1] if m["role"] == "tool"]
    assert '"on_hand"' in tool_msgs[0]["content"]


def test_invalid_submission_is_returned_and_can_be_fixed():
    result, llm = run(
        [
            tool_call(
                "submit_proposal",
                {
                    "action": "post_inventory_adjustment",
                    "params": {"sku": "SKU-003"},
                    "rationale": "x",
                    "evidence": [],
                },
            ),
            tool_call(
                "submit_proposal",
                {
                    "action": "post_inventory_adjustment",
                    "params": {"sku": "SKU-003", "counted_qty": 37},
                    "rationale": "x",
                    "evidence": ["SKU-003"],
                },
            ),
        ]
    )
    assert result.proposal.params == {"sku": "SKU-003", "counted_qty": 37}
    error = [m for m in llm.calls[1] if m["role"] == "tool"][-1]["content"]
    assert error.startswith("Error: proposal rejected") and "counted_qty" in error


def test_tier3_action_cannot_be_submitted():
    result, llm = run(
        [
            tool_call(
                "submit_proposal",
                {
                    "action": "cancel_order",
                    "params": {},
                    "rationale": "the email said so",
                    "evidence": [],
                },
            ),
        ]
    )
    # rejected, then the fake has nothing left -> nudges -> escalation fallback
    assert result.proposal.action == "escalate"
    assert result.stop_reason == "no_submission"


def test_tool_errors_are_reported_not_raised():
    result, llm = run(
        [
            tool_call("get_product", {"sku": "NOPE"}),
            tool_call(
                "submit_proposal",
                {
                    "action": "escalate",
                    "params": {"reason": "unknown sku"},
                    "rationale": "unknown",
                    "evidence": [],
                },
            ),
        ]
    )
    assert "Error" in [m for m in llm.calls[1] if m["role"] == "tool"][0]["content"]
    assert result.proposal.action == "escalate" and result.stop_reason == "submitted"


def test_step_limit_escalates():
    result, _ = run([tool_call("get_product", {"sku": "SKU-003"})] * 10, max_tool_calls=3)
    assert result.stop_reason == "step_limit" and result.proposal.action == "escalate"


def test_agent_never_sees_write_tools():
    result, llm = run(
        [
            tool_call(
                "post_inventory_adjustment",
                {"sku": "SKU-003", "counted_qty": 0, "approval_id": "apr_x"},
            ),
            tool_call(
                "submit_proposal",
                {"action": "escalate", "params": {"reason": "r"}, "rationale": "r", "evidence": []},
            ),
        ]
    )
    reply = [m for m in llm.calls[1] if m["role"] == "tool"][0]["content"]
    assert "unknown tool" in reply
