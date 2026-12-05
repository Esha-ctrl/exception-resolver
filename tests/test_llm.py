"""Prompt-cache breakpoints: placed on the system prompt and the last message, never stored."""

from __future__ import annotations

import copy

from agents.llm import with_cache_breakpoints


def _marked(msg):
    c = msg["content"]
    return isinstance(c, list) and c[-1].get("cache_control") == {"type": "ephemeral"}


def test_breakpoints_on_system_and_last_message_only():
    msgs = [
        {"role": "system", "content": "sop"},
        {"role": "user", "content": "event"},
        {"role": "assistant", "content": "", "tool_calls": [{"id": "1"}]},
        {"role": "tool", "tool_call_id": "1", "content": "result"},
    ]
    before = copy.deepcopy(msgs)
    out = with_cache_breakpoints(msgs)
    assert msgs == before  # the stored conversation is unchanged
    assert _marked(out[0]) and _marked(out[3])
    assert out[1] == msgs[1] and out[2] == msgs[2]
    assert sum(_marked(m) for m in out if isinstance(m.get("content"), list)) <= 4


def test_assistant_tail_is_not_marked():
    msgs = [{"role": "system", "content": "sop"}, {"role": "assistant", "content": "x"}]
    assert with_cache_breakpoints(msgs)[1] == msgs[1]
