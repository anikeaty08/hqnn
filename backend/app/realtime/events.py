"""Event emission: write the row, then `NOTIFY` in the same transaction (realtime.md).

`job_events.id` is the monotonically increasing `event_id` clients resume from. The NOTIFY payload
carries ids and small numbers only (Postgres caps it at 8,000 bytes); anything larger is read back
from the database by id."""

from __future__ import annotations

import json
import uuid
from collections.abc import Callable

from sqlalchemy import event, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.jobs import JobEvent

CHANNEL = "events"
MAX_NOTIFY_BYTES = 7000

# Single-process fallback (SQLite tests / local dev without Postgres): the hub registers here.
_local_sinks: list[Callable[[dict], None]] = []


def add_local_sink(fn: Callable[[dict], None]) -> None:
    _local_sinks.append(fn)


def clear_local_sinks() -> None:
    _local_sinks.clear()


def wire(user_id: uuid.UUID, kind: str, event_id: int, payload: dict) -> dict:
    return {"event_id": event_id, "user_id": str(user_id), "kind": kind, "payload": payload}


async def emit(
    db: AsyncSession, user_id: uuid.UUID, kind: str, payload: dict | None = None, job_id: uuid.UUID | None = None
) -> int:
    payload = payload or {}
    ev = JobEvent(user_id=user_id, job_id=job_id, kind=kind, payload=payload)
    db.add(ev)
    await db.flush()
    msg = wire(user_id, kind, ev.id, payload)
    body = json.dumps(msg, default=str)
    if len(body.encode()) > MAX_NOTIFY_BYTES:
        msg = {"event_id": ev.id, "user_id": str(user_id), "kind": kind, "truncated": True}
        body = json.dumps(msg)
    if db.bind is not None and db.bind.dialect.name == "postgresql":
        await db.execute(text("SELECT pg_notify(:ch, :p)"), {"ch": CHANNEL, "p": body})  # delivered on commit
    else:
        def _after_commit(_session) -> None:
            for sink in list(_local_sinks):
                sink(msg)

        event.listen(db.sync_session, "after_commit", _after_commit, once=True)
    return ev.id
