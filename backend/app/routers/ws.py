"""The WebSocket endpoint: auth on the first frame, ping every 25s, per-connection rate limit,
ownership checks on every inbound event, `resume` replay (realtime.md)."""

from __future__ import annotations

import asyncio
import contextlib
import logging
import time
import uuid
from collections.abc import Awaitable, Callable

from fastapi import APIRouter, WebSocket, WebSocketDisconnect
from sqlalchemy import select

from app.config import get_settings
from app.core.db import session_scope
from app.core.deps import _upsert_user
from app.services.auth import check_session
from app.core.errors import AppError, RateLimited, Unauthorized
from app.core.security import SlidingWindowLimiter, hash_secret, looks_like_api_key, verify_jwt
from app.models.base import as_utc
from app.models.jobs import Job, JobEvent
from app.models.core import User
from app.models.support import ApiKey
from app.realtime.hub import Connection, hub
from app.realtime.protocol import Auth, JobCancel, JobSubscribe, Pong, Resume, parse_inbound

log = logging.getLogger(__name__)
router = APIRouter()
REPLAY_LIMIT = 500
AUTH_TIMEOUT = 10.0
# A model turn takes seconds. It runs beside the read loop, so one tab can have several chats answering
# at once and every other frame (pong, job subscribe, a second chat) is handled immediately.
LONG_RUNNING = {"chat.send"}
MAX_TURNS_PER_CONNECTION = 3
_TURNS: set[asyncio.Task] = set()  # the loop holds tasks weakly: a turn whose page was closed needs a strong reference

# Feature modules (Ask AI, Discovery) register their inbound handlers here.
Handler = Callable[[Connection, object], Awaitable[None]]
HANDLERS: dict[str, Handler] = {}


def handler(frame_type: str):
    def deco(fn: Handler) -> Handler:
        HANDLERS[frame_type] = fn
        return fn

    return deco


async def authenticate(token: str) -> tuple[uuid.UUID, int]:
    """→ (user_id, expiry epoch or 0 for non-expiring API keys)."""
    async with session_scope() as db:
        if looks_like_api_key(token):
            key = (await db.execute(select(ApiKey).where(ApiKey.key_hash == hash_secret(token), ApiKey.revoked_at.is_(None)))).scalar_one_or_none()
            if key is None or (key.expires_at is not None and as_utc(key.expires_at).timestamp() <= time.time()):
                raise Unauthorized("invalid API key")
            if key.scope != "full" or key.project_id is not None:  # the socket carries chat and every job: full keys only
                raise Unauthorized("this API key is limited; the live connection needs a full-access key")
            if (await db.execute(select(User.deleted_at).where(User.id == key.user_id))).scalar_one_or_none() is not None:
                raise Unauthorized("invalid API key")  # the account was deleted
            return key.user_id, int(as_utc(key.expires_at).timestamp()) if key.expires_at else 0
        claims = verify_jwt(token)
        user = await _upsert_user(db, claims.sub, claims.email, claims.name)  # same race-safe bootstrap as HTTP
        if claims.sid:  # a signed-out session cannot open a socket either
            await check_session(db, claims.sid, user.id)
        return user.id, claims.exp


async def owned_job(user_id: uuid.UUID, job_id: uuid.UUID) -> Job | None:
    """A user cannot subscribe to another user's job by guessing its id: not theirs → looks absent."""
    async with session_scope() as db:
        return (await db.execute(select(Job).where(Job.id == job_id, Job.owner_id == user_id))).scalar_one_or_none()


async def replay(conn: Connection, last_event_id: int) -> None:
    async with session_scope() as db:
        rows = (
            await db.execute(
                select(JobEvent).where(JobEvent.user_id == conn.user_id, JobEvent.id > last_event_id)
                .order_by(JobEvent.id).limit(REPLAY_LIMIT + 1)
            )
        ).scalars().all()  # fmt: skip
    if len(rows) > REPLAY_LIMIT:  # gap too large: the client refetches current state over HTTP
        conn.offer({"type": "resync"})
        return
    for r in rows:
        conn.offer(hub.frame(r.kind, r.id, r.payload))


def _spawn_turn(conn: Connection, frame, running: dict[str, asyncio.Task]) -> None:
    """One turn per chat at a time (a second message to the same chat waits for its answer); up to
    MAX_TURNS_PER_CONNECTION chats in parallel. The task outlives a disconnect so the answer is still
    stored and appears in history."""
    key = str(getattr(frame, "session_id", None) or uuid.uuid4())
    if key in running and getattr(frame, "type", None) == "chat.send" and getattr(frame, "agent_mode", None) in ("normal", "auto"):
        # The agent is working in this chat: what the user types now is handed to it (it reads it at its next step), not refused.
        steer = asyncio.create_task(_on_frame(conn, frame))
        _TURNS.add(steer)
        steer.add_done_callback(_TURNS.discard)
        return
    if key in running:
        conn.offer({"type": "chat.error", "session_id": key, "code": "busy", "message": "This chat is still answering. Wait for it to finish."})
        return
    if len(running) >= MAX_TURNS_PER_CONNECTION:
        conn.offer({"type": "chat.error", "session_id": key, "code": "busy", "message": f"Up to {MAX_TURNS_PER_CONNECTION} chats can answer at once."})
        return

    async def run() -> None:
        try:
            await _on_frame(conn, frame)
        except AppError as exc:
            conn.offer({"type": "chat.error", "session_id": key, "code": exc.code, "message": exc.message})
        except Exception:
            log.exception("chat turn failed")
            conn.offer({"type": "chat.error", "session_id": key, "code": "internal", "message": "Something went wrong answering that."})
        finally:
            running.pop(key, None)

    running[key] = task = asyncio.create_task(run())
    _TURNS.add(task)
    task.add_done_callback(_TURNS.discard)


async def _on_frame(conn: Connection, frame) -> None:
    if isinstance(frame, Pong):  # the client's reply to our ping: nothing to do (traffic keeps the ALB idle timer alive)
        return
    if isinstance(frame, Resume):
        await replay(conn, frame.last_event_id)
    elif isinstance(frame, JobSubscribe):
        job = await owned_job(conn.user_id, frame.job_id)
        if job is None:
            conn.offer({"type": "error", "code": "not_found", "message": "job not found"})
            return
        conn.subscribed_jobs.add(job.id)
        conn.offer({"type": "job.progress", "job_id": str(job.id), "pct": job.progress_pct, "status": job.status})
    elif isinstance(frame, JobCancel):
        from app.services.jobs import JobService

        async with session_scope() as db:
            await JobService(db).cancel(conn.user_id, frame.job_id)
    elif frame.type in HANDLERS:
        await HANDLERS[frame.type](conn, frame)
    else:
        conn.offer({"type": "error", "code": "unsupported", "message": f"no handler for {frame.type}"})


@router.websocket("/ws")
async def ws_endpoint(ws: WebSocket) -> None:
    s = get_settings()
    await ws.accept()
    conn: Connection | None = None
    writer: asyncio.Task | None = None
    try:
        # 1. the first frame must be auth
        try:
            first = parse_inbound(await asyncio.wait_for(ws.receive_json(), AUTH_TIMEOUT))
            if not isinstance(first, Auth):
                raise Unauthorized("first frame must be auth")
            user_id, exp = await authenticate(first.token)
        except (TimeoutError, ValueError, Unauthorized, AppError):
            await ws.close(code=4401)
            return
        conn = Connection(user_id=user_id, send=ws.send_json)
        hub.register(conn)
        await ws.send_json({"type": "auth.ok"})

        async def write_loop() -> None:
            while True:
                frame = await conn.queue.get()
                await ws.send_json(frame)

        async def ping_loop() -> None:
            while True:  # keeps the ALB's 60 s idle timeout from closing a quiet socket
                await asyncio.sleep(s.ws_ping_seconds)
                if exp and exp < time.time():  # JWT expired: client reconnects with a fresh token
                    conn.offer({"type": "error", "code": "token_expired", "message": "reauthenticate"})
                    await asyncio.sleep(0.1)
                    await ws.close(code=4401)
                    return
                try:  # a signed-out session, a revoked API key or a deleted account ends the socket
                    await authenticate(first.token)
                except Unauthorized:
                    conn.offer({"type": "error", "code": "unauthorized", "message": "signed out"})
                    await asyncio.sleep(0.1)
                    await ws.close(code=4401)
                    return
                except Exception:  # noqa: BLE001 - a database blip must not drop a healthy socket
                    log.warning("socket auth recheck failed", exc_info=True)
                conn.offer({"type": "ping"})

        writer = asyncio.create_task(write_loop())
        pinger = asyncio.create_task(ping_loop())
        limiter = SlidingWindowLimiter(s.ws_rate_limit_per_minute)
        running: dict[str, asyncio.Task] = {}
        try:
            while not conn.closed:
                raw = await ws.receive_json()
                try:
                    limiter.check("ws")
                    frame = parse_inbound(raw)
                    if getattr(frame, "type", None) in LONG_RUNNING:
                        _spawn_turn(conn, frame, running)
                    else:
                        await _on_frame(conn, frame)
                except RateLimited as exc:
                    conn.offer({"type": "error", "code": exc.code, "message": exc.message})
                except AppError as exc:
                    conn.offer({"type": "error", "code": exc.code, "message": exc.message})
                except ValueError as exc:
                    conn.offer({"type": "error", "code": "bad_frame", "message": str(exc)})
                except WebSocketDisconnect:
                    raise
                except Exception:  # one failing handler must not drop the socket that carries every other event
                    log.exception("websocket handler failed for %s", raw.get("type") if isinstance(raw, dict) else "?")
                    conn.offer({"type": "error", "code": "internal", "message": "something went wrong handling that request"})
        finally:
            pinger.cancel()
    except WebSocketDisconnect:
        pass
    except Exception:
        log.exception("websocket error")
    finally:
        if writer:
            writer.cancel()
            with contextlib.suppress(asyncio.CancelledError, Exception):
                await writer
        if conn is not None:
            hub.unregister(conn)
