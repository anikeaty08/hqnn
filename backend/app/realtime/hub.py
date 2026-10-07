"""The realtime hub: one per API task.

A worker `NOTIFY`s; every API task `LISTEN`s and forwards the event only to sockets *it* holds for
that user, dropping it otherwise (realtime.md "Fan-out across API tasks"). Slow clients cannot stall
the hub: each connection has a bounded outbound queue, and an overflowing client is disconnected and
recovers with `resume`."""

from __future__ import annotations

import asyncio
import contextlib
import json
import logging
import uuid
from collections import defaultdict
from dataclasses import dataclass, field

from sqlalchemy import select

from app.core.db import session_scope
from app.models.jobs import JobEvent
from app.realtime import events

log = logging.getLogger(__name__)
OUTBOUND_QUEUE = 1000


@dataclass(eq=False)
class Connection:
    user_id: uuid.UUID
    send: object  # async callable(dict) → None
    queue: asyncio.Queue = field(default_factory=lambda: asyncio.Queue(maxsize=OUTBOUND_QUEUE))
    subscribed_jobs: set[uuid.UUID] = field(default_factory=set)
    closed: bool = False

    def offer(self, frame: dict) -> bool:
        try:
            self.queue.put_nowait(frame)
            return True
        except asyncio.QueueFull:
            self.closed = True
            return False


class Hub:
    def __init__(self) -> None:
        self._by_user: dict[uuid.UUID, set[Connection]] = defaultdict(set)
        self._listener_task: asyncio.Task | None = None

    def register(self, conn: Connection) -> None:
        self._by_user[conn.user_id].add(conn)

    def unregister(self, conn: Connection) -> None:
        self._by_user[conn.user_id].discard(conn)
        if not self._by_user[conn.user_id]:
            del self._by_user[conn.user_id]

    def connections(self, user_id: uuid.UUID) -> list[Connection]:
        return list(self._by_user.get(user_id, ()))

    @property
    def total(self) -> int:
        return sum(len(s) for s in self._by_user.values())

    @staticmethod
    def frame(kind: str, event_id: int | None, payload: dict | None) -> dict:
        out = {"type": kind, **(payload or {})}
        if event_id is not None:
            out["event_id"] = event_id
        return out

    async def dispatch(self, msg: dict) -> int:
        """Forward one NOTIFY/local event to this task's sockets for the target user. Returns how
        many sockets received it (0 is normal: the user's socket is on another task)."""
        uid = uuid.UUID(msg["user_id"])
        conns = self.connections(uid)
        if not conns:
            return 0
        payload = msg.get("payload")
        if msg.get("truncated"):  # too big for NOTIFY: read it back by id
            async with session_scope() as db:
                row = (await db.execute(select(JobEvent).where(JobEvent.id == msg["event_id"]))).scalar_one_or_none()
            payload = row.payload if row else {}
        frame = self.frame(msg["kind"], msg["event_id"], payload)
        job_id = (payload or {}).get("job_id")
        n = 0
        for c in conns:
            if c.offer(frame):
                n += 1
        _ = job_id
        return n

    def dispatch_local(self, msg: dict) -> None:
        asyncio.get_running_loop().create_task(self.dispatch(msg))

    async def broadcast_resync(self) -> None:
        for conns in list(self._by_user.values()):
            for c in list(conns):
                c.offer({"type": "resync"})

    async def start_listener(self, dsn: str | None) -> None:
        """Postgres LISTEN loop with reconnect; no-op without a Postgres DSN (tests, SQLite)."""
        if not dsn:
            events.add_local_sink(self.dispatch_local)
            return
        self._listener_task = asyncio.create_task(self._listen_forever(dsn))

    async def stop(self) -> None:
        if self._listener_task:
            self._listener_task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await self._listener_task
        events.clear_local_sinks()

    async def _listen_forever(self, dsn: str) -> None:
        import asyncpg

        backoff = 1.0
        first = True
        while True:
            conn = None
            try:
                conn = await asyncpg.connect(dsn)
                await conn.add_listener(events.CHANNEL, self._on_notify)
                if not first:
                    await self.broadcast_resync()  # notifications may have been missed while down
                first, backoff = False, 1.0
                while True:
                    await asyncio.sleep(30)
                    await conn.execute("SELECT 1")  # liveness probe; raises if the connection died
            except asyncio.CancelledError:
                raise
            except Exception:
                log.exception("LISTEN connection lost; reconnecting in %.0fs", backoff)
                await asyncio.sleep(backoff)
                backoff = min(backoff * 2, 30.0)
            finally:
                if conn is not None:
                    with contextlib.suppress(Exception):
                        await conn.close()

    def _on_notify(self, _conn, _pid, _channel, payload: str) -> None:
        try:
            asyncio.get_running_loop().create_task(self.dispatch(json.loads(payload)))
        except Exception:
            log.exception("bad NOTIFY payload")


hub = Hub()


def asyncpg_dsn(sqlalchemy_url: str) -> str | None:
    if not sqlalchemy_url.startswith("postgresql"):
        return None
    return sqlalchemy_url.replace("postgresql+asyncpg://", "postgresql://", 1)
