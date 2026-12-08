"""One streamed model call. Only this module talks to the model provider (through LiteLLM, so the model is a setting).

`complete(...)` is the production implementation; the graph takes any function with the same shape, so tests run
the whole agent with a scripted model and no network."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from typing import Any

from app.config import get_settings

# (messages, tool specs, tool_choice, on_token) -> {"content": str, "tool_calls": [{"id","name","arguments"}], "usage": (in, out)}
ModelFn = Callable[[list[dict], list[dict], Any, Callable[[str], Awaitable[None]]], Awaitable[dict]]

SHOW_AFTER = 120  # a reply that has not asked for a tool after this many characters is the answer: start showing it


def provider_model(name: str) -> str:
    return name.removeprefix("litellm/")


async def complete(messages: list[dict], tools: list[dict], tool_choice: Any, on_token: Callable[[str], Awaitable[None]]) -> dict:
    import litellm

    s = get_settings()
    kw: dict[str, Any] = {"model": provider_model(s.openai_model), "api_key": s.openai_api_key or None, "messages": messages, "temperature": 0.2,
                          "stream": True, "stream_options": {"include_usage": True}}  # fmt: skip
    if tools:
        kw["tools"] = tools
        if tool_choice:
            kw["tool_choice"] = tool_choice
    buf, shown, saw_tool = "", False, False
    content_parts: list[str] = []
    calls: dict[int, dict] = {}
    usage = (0, 0)
    stream = await litellm.acompletion(**kw)
    async for chunk in stream:
        u = getattr(chunk, "usage", None)
        if u is not None:
            usage = (int(getattr(u, "prompt_tokens", 0) or 0), int(getattr(u, "completion_tokens", 0) or 0))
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
    return {"content": "".join(content_parts), "tool_calls": ordered, "usage": usage}
