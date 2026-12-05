"""LLM access through LiteLLM, plus a scripted fake for tests (no network, no cost)."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from typing import Any, Protocol


@dataclass
class LLMReply:
    message: dict[str, Any]  # assistant message in OpenAI format, passed back unchanged
    cost_usd: float = 0.0
    input_tokens: int = 0
    output_tokens: int = 0


class LLM(Protocol):
    model: str

    async def __call__(self, messages: list[dict], tools: list[dict]) -> LLMReply: ...


class LiteLLMChat:
    def __init__(self, model: str | None = None, max_tokens: int = 4096) -> None:
        self.model = model or os.environ.get("MODEL_AGENT", "claude-haiku-5-5")
        self.max_tokens = max_tokens

    async def __call__(self, messages: list[dict], tools: list[dict]) -> LLMReply:
        import litellm

        litellm.suppress_debug_info = True
        resp = await litellm.acompletion(
            model=f"anthropic/{self.model}",
            messages=messages,
            tools=tools,
            max_tokens=self.max_tokens,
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
        )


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
