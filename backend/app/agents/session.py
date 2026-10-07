"""`AgentSession`: the Agents SDK's session interface implemented on our own tables
(ai-agents.md "Memory"). An edit or delete changes what the *next turn sees*, and a reconnect
replays from the database, because history lives in `chat_messages`, not in the SDK."""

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

    def __init__(self, session_id: uuid.UUID, branch_from: uuid.UUID | None = None, exclude: uuid.UUID | None = None):
        self.session_id = str(session_id)
        self._sid = session_id
        self.branch_from = branch_from  # edit-and-resend / regenerate: history ends at this message
        # The turn's own user message is already stored (so it can be edited/deleted); the SDK passes
        # it as the *new input*, so history must not repeat it or the model would see it twice.
        self.exclude = exclude

    async def get_items(self, limit: int | None = None) -> list[dict]:
        async with session_scope() as db:
            rows = (await db.execute(select(ChatMessage).where(ChatMessage.session_id == self._sid, ChatMessage.deleted_at.is_(None)).order_by(ChatMessage.created_at, ChatMessage.id))).scalars().all()
        items = []
        for r in rows:
            if r.role not in KEEP_ROLES or r.id == self.exclude:
                continue
            items.append({"role": r.role, "content": r.content, "_message_id": str(r.id)})
            if self.branch_from and r.id == self.branch_from:
                break
        items = [{k: v for k, v in i.items() if not k.startswith("_")} for i in items]
        return items[-limit:] if limit else items

    async def add_items(self, items: list[dict]) -> None:
        """Only user/assistant text is history. Tool traffic is recorded in `tool_calls` by the hooks
        and is not replayed (it would bloat context and could carry untrusted text forward)."""
        async with session_scope() as db:
            last = (await db.execute(select(ChatMessage).where(ChatMessage.session_id == self._sid, ChatMessage.deleted_at.is_(None)).order_by(ChatMessage.created_at.desc()).limit(1))).scalar_one_or_none()
            for it in items:
                role, text = it.get("role"), _text_of(it)
                if role not in KEEP_ROLES or not text:
                    continue
                if last is not None and last.role == role and last.content == text:
                    continue  # the service already stored this turn
                m = ChatMessage(session_id=self._sid, parent_id=last.id if last else None, role=role, content=text)
                db.add(m)
                await db.flush()
                last = m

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


_ = json
