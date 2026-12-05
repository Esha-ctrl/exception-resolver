"""Langfuse tracing (Langfuse Cloud EU, docs/decisions.md D7). One trace per case.

Trace = case: tagged with case id, variant, model and commit; the session is the eval run
(or worker run), so a run's traces are grouped. Inside: a span per graph node, a generation
per LLM call (tokens, cache tokens, cost) and a tool observation per MCP tool call.

Everything here is a no-op when LANGFUSE_PUBLIC_KEY/SECRET_KEY are not set or TRACING=0
(tests and CI), so tracing can never break or slow down a run that does not want it.
"""

from __future__ import annotations

import os
from collections.abc import Iterator
from contextlib import contextmanager, nullcontext
from typing import Any

_client: Any = None


def enabled() -> bool:
    return (
        os.environ.get("TRACING", "1") != "0"
        and bool(os.environ.get("LANGFUSE_PUBLIC_KEY"))
        and bool(os.environ.get("LANGFUSE_SECRET_KEY"))
    )


def client() -> Any:
    global _client
    if _client is None:
        from langfuse import get_client  # reads LANGFUSE_* from the environment

        _client = get_client()
    return _client


@contextmanager
def case_trace(
    case_id: str, *, variant: str, model: str, commit: str, session: str, event: dict
) -> Iterator[Any]:
    """The root observation of one case. Yields the observation (or None when disabled)."""
    if not enabled():
        yield None
        return
    from langfuse import propagate_attributes

    meta = {"case_id": case_id, "variant": variant, "model": model, "commit": commit[:7]}
    with (
        propagate_attributes(
            trace_name=f"{variant} {case_id}",
            session_id=session,
            tags=[variant, model, f"commit:{commit[:7]}", f"case:{case_id}"],
            metadata=meta,
        ),
        client().start_as_current_observation(
            name=f"{variant} agent", as_type="agent", input=event, metadata=meta
        ) as root,
    ):
        yield root


def observe(name: str, as_type: str = "span", **kw: Any):
    """Context manager for a child observation; a no-op when tracing is off."""
    if not enabled():
        return nullcontext(None)
    return client().start_as_current_observation(name=name, as_type=as_type, **kw)


def traced_node(name: str, fn: Any, as_type: str = "span") -> Any:
    """Wrap a LangGraph node so each run of it is a span in the case's trace."""

    async def node(state: Any) -> Any:
        with observe(name, as_type=as_type):
            return await fn(state)

    return node


def flush() -> None:
    if enabled() and _client is not None:
        _client.flush()
