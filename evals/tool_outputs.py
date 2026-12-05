"""Rebuild what the agent saw in a recorded eval case.

Results files keep each tool call's name and arguments, not its output. Calling the same read
tool with the same arguments on the same fresh in-memory ERP (with the case's `erp_patch`)
gives the same output: the runner starts every case from that ERP, and agents have no write
tools. Used by the replay export and the rationale-quality judge. No LLM calls.
"""

from __future__ import annotations

import json
from typing import Any

from mcp.shared.memory import create_connected_server_and_client_session

from erp.memory_adapter import InMemoryAdapter
from mcp_server.server import build_server


def _parse(text: str) -> Any:
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        return text


def _output(tool: str, result: Any) -> Any:
    """MCP returns one content block per record for list tools."""
    parsed = [_parse(getattr(b, "text", "")) for b in result.content]
    if tool.startswith("list_"):
        return parsed
    return parsed[0] if len(parsed) == 1 else parsed


def case_erp(case: dict) -> InMemoryAdapter:
    erp = InMemoryAdapter()
    for sku, notes in (case.get("erp_patch") or {}).get("product_notes", {}).items():
        erp.set_product_notes(sku, notes)
    return erp


async def rebuild_steps(case: dict, trace: list[dict]) -> list[dict]:
    """[{tool, args, error, output}] for every recorded tool call except submit_proposal."""
    steps = []
    server = build_server("single", case_erp(case))
    async with create_connected_server_and_client_session(server) as session:
        for t in trace:
            if t["tool"] == "submit_proposal":
                continue
            result = await session.call_tool(t["tool"], t.get("args") or {})
            steps.append(
                {
                    "tool": t["tool"],
                    "args": t.get("args") or {},
                    "error": bool(result.isError),
                    "output": _output(t["tool"], result),
                }
            )
    return steps


def compact(value: Any) -> str:
    """One readable line per record; the same text goes to the judge and the human grader."""
    if isinstance(value, list):
        return "\n".join(f"  - {compact(v)}" for v in value) if value else "  (none)"
    if isinstance(value, dict):
        parts = []
        for k, v in value.items():
            if isinstance(v, list) and v and isinstance(v[0], dict):
                v = "[" + "; ".join(", ".join(f"{a}={b}" for a, b in x.items()) for x in v) + "]"
            parts.append(f"{k}={v}")
        return ", ".join(parts)
    return str(value)


def render_steps(steps: list[dict]) -> str:
    lines = []
    for i, s in enumerate(steps, 1):
        args = ", ".join(f"{k}={v}" for k, v in s["args"].items())
        out = compact(s["output"])
        sep = "\n" if "\n" in out else " "
        lines.append(f"{i}. {s['tool']}({args}) ->{sep}{out}")
    return "\n".join(lines)
