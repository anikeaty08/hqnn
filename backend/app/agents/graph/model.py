"""One streamed model call. Only this module talks to the model provider (through LiteLLM, so the model is a setting).

`complete(...)` is the production implementation; the graph takes any function with the same shape, so tests run
the whole agent with a scripted model and no network."""

from __future__ import annotations

import logging
from collections.abc import Awaitable, Callable
from typing import Any

from app.config import get_settings

# (messages, tool specs, tool_choice, on_token) -> {"content": str, "tool_calls": [{"id","name","arguments"}], "usage": (in, out)}
ModelFn = Callable[[list[dict], list[dict], Any, Callable[[str], Awaitable[None]]], Awaitable[dict]]

log = logging.getLogger(__name__)

SHOW_AFTER = 120  # a reply that has not asked for a tool after this many characters is the answer: start showing it


def provider_model(name: str) -> str:
    return name.removeprefix("litellm/")


def with_cache_marks(model: str, messages: list[dict], tools: list[dict]) -> tuple[list[dict], list[dict]]:
    """Claude only caches what is marked. Mark the end of the fixed part (tools, system prompt) and the end of the
    conversation so far, so each step of a long run re-reads the earlier steps from the cache. OpenAI models cache
    automatically from an identical prompt start, so they are left as they are; the order (system, tools, history,
    newest) is what makes that work."""
    if "claude" not in model.lower():
        return messages, tools
    mark = {"type": "ephemeral"}
    out = [dict(m) for m in messages]
    if out and out[0].get("role") == "system" and isinstance(out[0].get("content"), str):
        out[0]["content"] = [{"type": "text", "text": out[0]["content"], "cache_control": mark}]
    if len(out) > 1 and isinstance(out[-1].get("content"), str) and out[-1]["content"]:
        out[-1]["content"] = [{"type": "text", "text": out[-1]["content"], "cache_control": mark}]
    return out, tools


def cached_tokens(usage: Any) -> int:
    """Prompt tokens the provider served from its cache (OpenAI: prompt_tokens_details; Claude via LiteLLM: cache_read_input_tokens)."""
    details = getattr(usage, "prompt_tokens_details", None)
    n = getattr(details, "cached_tokens", 0) if details is not None else 0
    return int(n or getattr(usage, "cache_read_input_tokens", 0) or 0)


async def complete(messages: list[dict], tools: list[dict], tool_choice: Any, on_token: Callable[[str], Awaitable[None]]) -> dict:
    import litellm

    s = get_settings()
    model_name = provider_model(s.openai_model)
    messages, tools = with_cache_marks(model_name, messages, tools)
    kw: dict[str, Any] = {"model": model_name, "api_key": s.openai_api_key or None, "messages": messages, "temperature": 0.2,
                          "stream": True, "stream_options": {"include_usage": True}}  # fmt: skip
    if tools:
        kw["tools"] = tools
        if tool_choice:
            kw["tool_choice"] = tool_choice
    buf, shown, saw_tool = "", False, False
    content_parts: list[str] = []
    calls: dict[int, dict] = {}
    usage, cached = (0, 0), 0
    stream = await litellm.acompletion(**kw)
    async for chunk in stream:
        u = getattr(chunk, "usage", None)
        if u is not None:
            usage = (int(getattr(u, "prompt_tokens", 0) or 0), int(getattr(u, "completion_tokens", 0) or 0))
            cached = cached_tokens(u)
        if not getattr(chunk, "choices", None):
            continue
        delta = chunk.choices[0].delta
        for tc in getattr(delta, "tool_calls", None) or []:
            saw_tool = True
            slot = calls.setdefault(tc.index or 0, {"id": "", "name": "", "arguments": ""})
            if tc.id:
                slot["id"] = tc.id
            fn = getattr(tc, "function", None)
            if fn is not None:
                slot["name"] += getattr(fn, "name", None) or ""
                slot["arguments"] += getattr(fn, "arguments", None) or ""
        piece = getattr(delta, "content", None)
        if piece:
            content_parts.append(piece)
            if shown:
                await on_token(piece)
            elif not saw_tool:
                buf += piece
                if len(buf) >= SHOW_AFTER:  # it is not announcing a tool call: this is the answer, show it as it arrives
                    shown = True
                    await on_token(buf)
                    buf = ""
    if buf and not saw_tool:  # a short answer, held back until it was clear it was not a preface to a tool call
        await on_token(buf)
    ordered = [calls[i] for i in sorted(calls)]
    for n, c in enumerate(ordered):
        c["id"] = c["id"] or f"call_{n}"
    if usage[0]:
        log.info("model call: %d prompt tokens, %d from the cache (%d%%)", usage[0], cached, 100 * cached // usage[0])
    return {"content": "".join(content_parts), "tool_calls": ordered, "usage": usage, "cached": cached}
