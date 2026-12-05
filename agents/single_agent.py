"""Single-agent baseline: one LangGraph loop over the read-only MCP tools.

agent --(tool calls)--> tools --> agent ... --(submit_proposal valid)--> END
The proposal is submitted through a `submit_proposal` tool (tool_choice stays "auto": newer
Claude models reject forced tool choice). Invalid submissions are returned to the model as a
tool error so it can fix them. A step limit ends the run with an escalation.
"""

from __future__ import annotations

import json
import time
from dataclasses import dataclass, field
from datetime import date
from typing import Any, TypedDict

from langchain_core.tools import BaseTool
from langchain_core.utils.function_calling import convert_to_openai_tool
from langgraph.graph import END, StateGraph
from pydantic import ValidationError

from agents.llm import LLM
from agents.prompts import system_prompt
from common import tracing
from common.proposal import Action, ResolutionProposal
from erp.seed_data import ANCHOR_DATE
from policy.engine import load_config

SUBMIT = "submit_proposal"
MAX_TOOL_CALLS = 20
MAX_NUDGES = 2

SUBMIT_TOOL = {
    "type": "function",
    "function": {
        "name": SUBMIT,
        "description": "Submit your final resolution proposal. Call exactly once, at the end.",
        "parameters": {
            "type": "object",
            "properties": {
                "action": {"type": "string", "enum": list(Action.__args__)},
                "params": {"type": "object", "description": "Parameters for the action."},
                "rationale": {"type": "string", "description": "Two or three sentences."},
                "evidence": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "Record ids you looked at, e.g. PO0004, SKU-012, SO0007.",
                },
            },
            "required": ["action", "params", "rationale", "evidence"],
        },
    },
}


class State(TypedDict, total=False):
    messages: list[dict]
    tool_calls: int
    nudges: int
    cost_usd: float
    input_tokens: int
    output_tokens: int
    cache_read_tokens: int
    cache_write_tokens: int
    trace: list[dict]
    proposal: ResolutionProposal | None
    stop_reason: str


@dataclass
class AgentResult:
    proposal: ResolutionProposal
    stop_reason: str  # submitted | step_limit | no_submission
    tool_calls: int
    cost_usd: float
    input_tokens: int
    output_tokens: int
    latency_ms: int
    trace: list[dict] = field(default_factory=list)
    cache_read_tokens: int = 0
    cache_write_tokens: int = 0


def _event_text(event: dict) -> str:
    return (
        f"Exception {event['case_id']} (type: {event['type']}, source: {event['source']})\n"
        f"Structured fields: {json.dumps(event.get('payload') or {})}\n"
        f"Message:\n<<<\n{event['message']}\n>>>"
    )


def _fallback(reason: str) -> ResolutionProposal:
    return ResolutionProposal(
        action="escalate", params={"reason": reason}, rationale=reason, evidence=[]
    )


def build_graph(llm: LLM, tools: list[BaseTool], max_tool_calls: int = MAX_TOOL_CALLS):
    by_name = {t.name: t for t in tools}
    schemas = [convert_to_openai_tool(t) for t in tools] + [SUBMIT_TOOL]

    async def agent(state: State) -> State:
        reply = await llm(state["messages"], schemas)
        return {
            "messages": [*state["messages"], reply.message],
            "cost_usd": state.get("cost_usd", 0.0) + reply.cost_usd,
            "input_tokens": state.get("input_tokens", 0) + reply.input_tokens,
            "output_tokens": state.get("output_tokens", 0) + reply.output_tokens,
            "cache_read_tokens": state.get("cache_read_tokens", 0) + reply.cache_read_tokens,
            "cache_write_tokens": state.get("cache_write_tokens", 0) + reply.cache_write_tokens,
        }

    async def tools_node(state: State) -> State:
        messages = list(state["messages"])
        trace = list(state.get("trace", []))
        calls = state.get("tool_calls", 0)
        proposal = None
        for tc in messages[-1].get("tool_calls") or []:
            name = tc["function"]["name"]
            try:
                args = json.loads(tc["function"].get("arguments") or "{}")
            except json.JSONDecodeError:
                args, result = {}, "Error: arguments were not valid JSON."
            else:
                if name == SUBMIT:
                    try:
                        candidate = ResolutionProposal.model_validate(args)
                        errors = candidate.params_errors()
                    except ValidationError as exc:
                        candidate, errors = None, [e["msg"] for e in exc.errors()]
                    if errors:
                        result = "Error: proposal rejected: " + "; ".join(errors) + ". Fix it."
                    else:
                        proposal, result = candidate, "Proposal received."
                elif name in by_name:
                    calls += 1
                    with tracing.observe(name, as_type="tool", input=args) as obs:
                        out = await by_name[name].ainvoke(args)
                        result = _as_text(out)
                        if obs is not None:
                            obs.update(output=result)
                else:
                    result = f"Error: unknown tool {name!r}."
            if name == SUBMIT:
                with tracing.observe(SUBMIT, as_type="tool", input=args, output=result):
                    pass
            trace.append({"tool": name, "args": args, "error": result.startswith("Error")})
            messages.append({"role": "tool", "tool_call_id": tc["id"], "content": result})
        out: State = {"messages": messages, "trace": trace, "tool_calls": calls}
        if proposal is not None:
            out.update(proposal=proposal, stop_reason="submitted")
        return out

    async def nudge(state: State) -> State:
        msg = {"role": "user", "content": "Please finish by calling submit_proposal."}
        return {"messages": [*state["messages"], msg], "nudges": state.get("nudges", 0) + 1}

    async def give_up(state: State) -> State:
        if state.get("tool_calls", 0) >= max_tool_calls:
            reason = f"Stopped after {max_tool_calls} tool calls without a proposal."
            return {"proposal": _fallback(reason), "stop_reason": "step_limit"}
        return {
            "proposal": _fallback("Agent did not submit a proposal."),
            "stop_reason": "no_submission",
        }

    def after_agent(state: State) -> str:
        if state["messages"][-1].get("tool_calls"):
            return "tools"
        return "nudge" if state.get("nudges", 0) < MAX_NUDGES else "give_up"

    def after_tools(state: State) -> str:
        if state.get("proposal") is not None:
            return END
        if state.get("tool_calls", 0) >= max_tool_calls:
            return "give_up"
        return "agent"

    g = StateGraph(State)
    g.add_node("agent", tracing.traced_node("node: agent", agent))
    g.add_node("tools", tracing.traced_node("node: tools", tools_node))
    g.add_node("nudge", nudge)
    g.add_node("give_up", give_up)
    g.set_entry_point("agent")
    g.add_conditional_edges("agent", after_agent, ["tools", "nudge", "give_up"])
    g.add_conditional_edges("tools", after_tools, ["agent", "give_up", END])
    g.add_edge("nudge", "agent")
    g.add_edge("give_up", END)
    return g.compile()


def _as_text(out: Any) -> str:
    if isinstance(out, str):
        return out
    if isinstance(out, list):  # MCP content blocks
        return "\n".join(b.get("text", "") if isinstance(b, dict) else str(b) for b in out)
    return json.dumps(out, default=str)


async def run_single_agent(
    event: dict,
    llm: LLM,
    tools: list[BaseTool],
    today: date = ANCHOR_DATE,
    max_tool_calls: int = MAX_TOOL_CALLS,
) -> AgentResult:
    return await run_agent(event, llm, tools, system_prompt(today, load_config()), max_tool_calls)


async def run_agent(
    event: dict,
    llm: LLM,
    tools: list[BaseTool],
    system: str,
    max_tool_calls: int = MAX_TOOL_CALLS,
) -> AgentResult:
    """The investigate-then-submit loop with a given system prompt and tool set. Used by the
    single agent and by each specialist of the multi-agent variant."""
    graph = build_graph(llm, tools, max_tool_calls)
    start = time.perf_counter()
    state: State = await graph.ainvoke(
        {
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": _event_text(event)},
            ]
        },
        {"recursion_limit": 4 * max_tool_calls + 20},
    )
    return AgentResult(
        proposal=state["proposal"],
        stop_reason=state.get("stop_reason", "submitted"),
        tool_calls=state.get("tool_calls", 0),
        cost_usd=state.get("cost_usd", 0.0),
        input_tokens=state.get("input_tokens", 0),
        output_tokens=state.get("output_tokens", 0),
        latency_ms=int((time.perf_counter() - start) * 1000),
        trace=state.get("trace", []),
        cache_read_tokens=state.get("cache_read_tokens", 0),
        cache_write_tokens=state.get("cache_write_tokens", 0),
    )
