"""What a chat turn is doing right now, saved on the chat so a page that was closed (or reloaded, or opened on
another device) can show it again and pick up the answer when it lands.

A turn writes here as it goes and clears it when it ends. If the server running it dies (a deploy), the
marker simply goes stale and the chat is shown as interrupted instead of working forever."""

from __future__ import annotations

import time
import uuid
from datetime import datetime, timedelta

from sqlalchemy import select

from app.core.db import session_scope
from app.core.errors import Conflict
from app.models.ai import ChatSession
from app.models.base import as_utc, utcnow

FRESH_FOR = timedelta(seconds=120)  # no sign of life for this long: the turn is gone
SAVE_EVERY_S = 5.0  # token streaming only refreshes the marker this often


def is_fresh(working: dict | None) -> bool:
    if not working or not working.get("beat"):
        return False
    return utcnow() - as_utc(datetime.fromisoformat(working["beat"])) < FRESH_FOR


class TurnProgress:
    def __init__(self) -> None:
        self.sid: uuid.UUID | None = None
        self.state: dict = {}
        self._saved_at = 0.0

    async def begin(self, sid: uuid.UUID, text: str) -> None:
        """Mark the chat as answering. A second turn while one is still alive is refused."""
        now = utcnow().isoformat()
        self.state = {"since": now, "beat": now, "text": text[:2000], "steps": [], "jobs": [], "approvals": [], "question": None}
        async with session_scope() as db:
            cs = (await db.execute(select(ChatSession).where(ChatSession.id == sid).with_for_update())).scalar_one()
            if is_fresh(cs.working):
                raise Conflict("This chat is still answering. Open it again in a moment to see the answer.")
            cs.working = dict(self.state)
        self.sid = sid
        self._saved_at = time.monotonic()

    async def note(self, kind: str, value, steps: list[dict]) -> None:
        """Something the page would show: a tool call, the task list, a job, an approval or a question."""
        if kind == "job":
            self.state["jobs"] = [j for j in self.state["jobs"] if j.get("job_id") != value.get("job_id")] + [value]
        elif kind == "approval":
            self.state["approvals"] = [*self.state["approvals"], value]
        elif kind == "question":
            self.state["question"] = value
        await self._save(steps)

    async def beat(self, steps: list[dict]) -> None:
        if time.monotonic() - self._saved_at >= SAVE_EVERY_S:
            await self._save(steps)

    async def end(self) -> None:
        if self.sid is None:
            return
        sid, self.sid = self.sid, None
        async with session_scope() as db:
            cs = (await db.execute(select(ChatSession).where(ChatSession.id == sid))).scalar_one_or_none()
            if cs is not None:
                cs.working = None

    async def _save(self, steps: list[dict]) -> None:
        if self.sid is None:
            return
        self.state["steps"] = [dict(s) for s in steps]
        self.state["beat"] = utcnow().isoformat()
        async with session_scope() as db:
            cs = (await db.execute(select(ChatSession).where(ChatSession.id == self.sid))).scalar_one_or_none()
            if cs is not None:
                cs.working = dict(self.state)
        self._saved_at = time.monotonic()


def describe(working: dict | None) -> dict:
    """The page's view of a chat's turn: working now, interrupted (the server went away), or idle."""
    if not working:
        return {"working": False, "interrupted": False}
    if not is_fresh(working):
        return {"working": False, "interrupted": True}
    return {"working": True, "interrupted": False, **{k: working.get(k) for k in ("since", "text", "steps", "jobs", "approvals", "question")}}
