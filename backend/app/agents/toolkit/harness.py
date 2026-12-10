"""The agent's own task list, as Claude Code and Codex keep one: for a question that needs several steps
the agent writes a short plan, then checks items off as it goes. The user watches it live under
"Thinking", and it is stored with the answer, so history shows how the answer was reached."""

from __future__ import annotations

from app.agents.context import AppContext
from app.core.errors import Invalid

STATUSES = ("pending", "doing", "done")
MAX_ITEMS = 10


async def update_plan(ctx: AppContext, items: list[dict]) -> dict:
    """Replace the task list. Each item: {"text": short step, "status": "pending" | "doing" | "done"}."""
    if not items or len(items) > MAX_ITEMS:
        raise Invalid(f"a plan has 1 to {MAX_ITEMS} items")
    clean = []
    for it in items:
        text = " ".join(str((it or {}).get("text", "")).split())[:160]
        status = (it or {}).get("status", "pending")
        if not text:
            raise Invalid("every plan item needs text")
        if status not in STATUSES:
            raise Invalid(f"status must be one of {STATUSES}")
        clean.append({"text": text, "status": status})
    if sum(1 for it in clean if it["status"] == "doing") > 1:
        raise Invalid("only one item can be in progress at a time")
    ctx.plan = clean
    if ctx.emit is not None:
        await ctx.emit("chat.plan", {"items": clean})
    left = [it["text"] for it in clean if it["status"] != "done"]
    return {"ok": True, "remaining": left, "note": "keep the plan current: mark an item done as soon as it is finished"}
