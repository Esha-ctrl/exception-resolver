"""LLM access through LiteLLM, plus a scripted fake for tests (no network, no cost)."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from typing import Any, Protocol


@dataclass
class LLMReply:
    message: dict[str, Any]  # assistant message in OpenAI format, passed back unchanged
    cost_usd: float = 0.0
    input_tokens: int = 0  # all prompt tokens, including cache reads and writes
    output_tokens: int = 0
    cache_read_tokens: int = 0
    cache_write_tokens: int = 0


CACHE = {"type": "ephemeral"}  # 5-minute TTL: calls within a case are seconds apart


def with_cache_breakpoints(messages: list[dict]) -> list[dict]:
    """Anthropic prompt caching: one breakpoint at the end of the system prompt (static, shared
    by every case of a variant; tools are cached with it because they come first) and one on
    the last message, which moves forward as the tool loop grows. Returns a copy; the stored
    conversation is never changed, so the cached prefix stays byte-identical."""

    def mark(msg: dict) -> dict:
        content = msg.get("content")
        if isinstance(content, str) and content:
            return {**msg, "content": [{"type": "text", "text": content, "cache_control": CACHE}]}
        return msg

    out = list(messages)
    if out and out[0].get("role") == "system":
        out[0] = mark(out[0])
    if len(out) > 1 and out[-1].get("role") in ("user", "tool"):
        out[-1] = mark(out[-1])
    return out


class LLM(Protocol):
    model: str

    async def __call__(self, messages: list[dict], tools: list[dict]) -> LLMReply: ...


class LiteLLMChat:
    def __init__(
        self, model: str | None = None, max_tokens: int = 4096, cache: bool | None = None
    ) -> None:
        self.model = model or os.environ.get("MODEL_AGENT", "claude-haiku-5-5")
        self.max_tokens = max_tokens
        self.cache = cache if cache is not None else os.environ.get("PROMPT_CACHE", "1") == "1"

    async def __call__(self, messages: list[dict], tools: list[dict]) -> LLMReply:
        import litellm

        litellm.suppress_debug_info = True
        resp = await litellm.acompletion(
            model=f"anthropic/{self.model}",
            messages=with_cache_breakpoints(messages) if self.cache else messages,
            tools=tools,
            max_tokens=self.max_tokens,
            num_retries=3,  # transient API errors (overload, rate limit) are not model behaviour
        )
        msg = resp.choices[0].message.model_dump(exclude_none=True)
        msg.setdefault("content", "")
        try:
            cost = float(litellm.completion_cost(completion_response=resp))
        except Exception:  # unknown price: record 0 rather than fail the run
            cost = 0.0
        usage = getattr(resp, "usage", None)
        return LLMReply(
            message=msg,
            cost_usd=cost,
            input_tokens=getattr(usage, "prompt_tokens", 0) or 0,
            output_tokens=getattr(usage, "completion_tokens", 0) or 0,
            cache_read_tokens=getattr(usage, "cache_read_input_tokens", 0) or 0,
            cache_write_tokens=getattr(usage, "cache_creation_input_tokens", 0) or 0,
        )


class TracedLLM:
    """Records every call as a Langfuse generation (tokens, cache tokens, cost in USD as
    LiteLLM computed it). Transparent when tracing is off."""

    def __init__(self, inner: LLM) -> None:
        self.inner, self.model = inner, inner.model

    async def __call__(self, messages: list[dict], tools: list[dict]) -> LLMReply:
        from common import tracing

        with tracing.observe("llm", as_type="generation", model=self.model, input=messages) as gen:
            reply = await self.inner(messages, tools)
            if gen is not None:
                gen.update(
                    output=reply.message,
                    usage_details={
                        "input": reply.input_tokens
                        - reply.cache_read_tokens
                        - reply.cache_write_tokens,
                        "cache_read_input_tokens": reply.cache_read_tokens,
                        "cache_creation_input_tokens": reply.cache_write_tokens,
                        "output": reply.output_tokens,
                    },
                    cost_details={"total": reply.cost_usd},
                )
            return reply


@dataclass
class FakeLLM:
    """Returns scripted assistant messages in order. Records what it was sent."""

    script: list[dict[str, Any]]
    model: str = "fake"
    calls: list[list[dict]] = field(default_factory=list)

    async def __call__(self, messages: list[dict], tools: list[dict]) -> LLMReply:
        self.calls.append(list(messages))
        if not self.script:
            return LLMReply(message={"role": "assistant", "content": "I am done."})
        return LLMReply(message={"role": "assistant", "content": "", **self.script.pop(0)})


def tool_call(name: str, args: dict, call_id: str | None = None) -> dict:
    """Build a scripted assistant message with one tool call (for FakeLLM)."""
    import json
    import uuid

    return {
        "tool_calls": [
            {
                "id": call_id or f"call_{uuid.uuid4().hex[:8]}",
                "type": "function",
                "function": {"name": name, "arguments": json.dumps(args)},
            }
        ]
    }
