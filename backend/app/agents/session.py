"""`AgentSession`: the Agents SDK's session interface implemented on our own tables
(ai-agents.md "Memory"). An edit or delete changes what the *next turn sees*, and a reconnect
replays from the database, because history lives in `chat_messages`, not in the SDK.

A conversation is a tree: every message points at the one it answers (`parent_id`), and editing a
message starts a sibling branch. The model sees only the branch being continued — the chain of
parents from `tip` back to the root — never a discarded version."""

from __future__ import annotations

import json
import uuid

from sqlalchemy import select

from app.core.db import session_scope
from app.models.ai import ChatMessage
from app.models.base import utcnow

KEEP_ROLES = ("user", "assistant")


def _text_of(item: dict) -> str | None:
    content = item.get("content")
    if isinstance(content, str):
        return content
    if isinstance(content, list):  # [{"type": "input_text"|"output_text", "text": ...}]
        parts = [p.get("text", "") for p in content if isinstance(p, dict) and p.get("type") in ("input_text", "output_text", "text")]
        return "".join(parts) or None
    return None


class AgentSession:
    """Implements `agents.memory.Session` (structurally) over `chat_messages`."""

    session_settings = None

    def __init__(self, session_id: uuid.UUID, tip: uuid.UUID | None = None, exclude: uuid.UUID | None = None, branch: bool = False):
        self.session_id = str(session_id)
        self._sid = session_id
        # branch=True: history is the parent chain ending at `tip` (None = a new root, no history).
        # branch=False: every live message in time order (tools and tests that read a whole session).
        self.tip = tip
        self.branch = branch
        # The turn's own user message is already stored (so it can be edited/deleted); the SDK passes
        # it as the *new input*, so history must not repeat it or the model would see it twice.
        self.exclude = exclude

    async def get_items(self, limit: int | None = None) -> list[dict]:
        async with session_scope() as db:
            rows = (await db.execute(select(ChatMessage).where(ChatMessage.session_id == self._sid, ChatMessage.deleted_at.is_(None)).order_by(ChatMessage.created_at, ChatMessage.id))).scalars().all()
        if self.branch:
            by_id = {r.id: r for r in rows}
            chain, cur, seen = [], by_id.get(self.tip) if self.tip else None, set()
            while cur is not None and cur.id not in seen:
                seen.add(cur.id)
                chain.append(cur)
                cur = by_id.get(cur.parent_id) if cur.parent_id else None
            rows = list(reversed(chain))
        items = [{"role": r.role, "content": r.content} for r in rows if r.role in KEEP_ROLES and r.id != self.exclude]
        return items[-limit:] if limit else items

    async def add_items(self, items: list[dict]) -> None:
        """Deliberately a no-op. The SDK calls this after every run, including runs whose answer a
        guardrail then discards; storing them put raw JSON and abandoned drafts ("I'll look up...")
        into the history the model rereads. `AskService` is the only writer: one user message and
        one final answer per turn."""
        return None

    async def pop_item(self) -> dict | None:
        async with session_scope() as db:
            m = (await db.execute(select(ChatMessage).where(ChatMessage.session_id == self._sid, ChatMessage.deleted_at.is_(None)).order_by(ChatMessage.created_at.desc()).limit(1))).scalar_one_or_none()
            if m is None:
                return None
            m.deleted_at = utcnow()
            return {"role": m.role, "content": m.content}

    async def clear_session(self) -> None:
        async with session_scope() as db:
            for m in (await db.execute(select(ChatMessage).where(ChatMessage.session_id == self._sid, ChatMessage.deleted_at.is_(None)))).scalars():
                m.deleted_at = utcnow()


_ = (json, _text_of)
