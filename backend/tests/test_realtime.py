import asyncio
import json
import uuid

import pytest
from starlette.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from app.core.security import mint_dev_token
from app.realtime import protocol as p


# ---------------- protocol ----------------
def test_inbound_frames_validate_and_reject_garbage():
    jid = str(uuid.uuid4())
    assert isinstance(p.parse_inbound({"type": "job.subscribe", "job_id": jid}), p.JobSubscribe)
    assert p.parse_inbound({"type": "resume", "last_event_id": 5}).last_event_id == 5
    assert p.parse_inbound({"type": "chat.send", "text": "hi", "subject": {"kind": "molecule", "id": jid}}).text == "hi"
    for bad in ({"type": "nope"}, {"type": "job.subscribe", "job_id": "x"}, {"type": "chat.send", "text": ""}, {"type": "chat.send", "text": "x" * 9000},
                {"type": "agent.start", "project_id": jid, "goal": "ok goal", "budget_cents": -1}, {}, "string", None):  # fmt: skip
        with pytest.raises(ValueError):
            p.parse_inbound(bad)


# ---------------- hub (no sockets) ----------------
async def test_hub_delivers_only_to_this_tasks_sockets_for_that_user(users):
    from app.realtime.events import wire
    from app.realtime.hub import Connection, Hub

    hub = Hub()
    a1, a2, b = (Connection(users["alice"], None), Connection(users["alice"], None), Connection(users["bob"], None))
    for c in (a1, a2, b):
        hub.register(c)
    n = await hub.dispatch(wire(users["alice"], "job.progress", 7, {"job_id": "j", "pct": 50}))
    assert n == 2 and a1.queue.get_nowait() == {"type": "job.progress", "job_id": "j", "pct": 50, "event_id": 7} and b.queue.empty()
    assert await hub.dispatch(wire(users["eve"], "job.progress", 8, {})) == 0  # the user's socket is on another task: dropped, normal
    hub.unregister(a1)
    assert hub.total == 2 and [c for c in hub.connections(users["alice"])] == [a2]


async def test_slow_client_is_cut_off_not_allowed_to_stall_the_hub(users):
    from app.realtime.hub import OUTBOUND_QUEUE, Connection

    c = Connection(users["alice"], None)
    assert all(c.offer({"i": i}) for i in range(OUTBOUND_QUEUE)) and not c.offer({"i": "overflow"}) and c.closed


async def test_oversized_events_are_notified_by_id_and_read_back(users):
    from app.core.db import session_scope
    from app.realtime import events
    from app.realtime.hub import Connection, Hub

    hub, seen = Hub(), []
    events.add_local_sink(lambda m: seen.append(m))
    big = {"blob": "x" * 20_000}
    async with session_scope() as db:
        eid = await events.emit(db, users["alice"], "job.done", big)
    assert seen[0]["truncated"] and seen[0]["event_id"] == eid and "payload" not in seen[0]  # NOTIFY carries ids, not 20 kB
    c = Connection(users["alice"], None)
    hub.register(c)
    await hub.dispatch(seen[0])
    assert c.queue.get_nowait()["blob"] == "x" * 20_000  # re-read from the database
    events.clear_local_sinks()


async def test_events_are_delivered_after_commit_and_never_on_rollback(users):
    from app.core.db import session_scope
    from app.realtime import events

    got = []
    events.add_local_sink(got.append)
    with pytest.raises(RuntimeError):
        async with session_scope() as db:
            await events.emit(db, users["alice"], "x", {})
            raise RuntimeError("boom")
    assert got == []  # a rolled-back change must not announce itself
    async with session_scope() as db:
        await events.emit(db, users["alice"], "y", {})
    assert [g["kind"] for g in got] == ["y"]
    events.clear_local_sinks()


def test_asyncpg_dsn_only_for_postgres():
    from app.realtime.hub import asyncpg_dsn

    assert asyncpg_dsn("postgresql+asyncpg://u:p@h/db") == "postgresql://u:p@h/db" and asyncpg_dsn("sqlite+aiosqlite://") is None


# ---------------- the endpoint ----------------
@pytest.fixture
def ws_app(tmp_path):
    """The real app on a file-backed SQLite DB (NullPool), driven by Starlette's TestClient."""
    from sqlalchemy.ext.asyncio import create_async_engine
    from sqlalchemy.pool import NullPool

    from app.clients.queue import MemoryQueue, set_queue
    from app.core import db as dbmod
    from app.main import create_app
    from app.models import Base
    from app.models.seed import seed_all

    engine = create_async_engine(f"sqlite+aiosqlite:///{tmp_path}/ws.db", poolclass=NullPool)

    async def setup():
        async with engine.begin() as c:
            await c.run_sync(Base.metadata.create_all)
        dbmod.set_engine(engine)
        async with dbmod.session_scope() as s:
            await seed_all(s)

    asyncio.run(setup())
    set_queue(MemoryQueue())
    with TestClient(create_app()) as tc:
        tc._open = []
        try:
            yield tc
        finally:  # a failing assertion must not leave a socket open and hang the teardown
            for w in tc._open:
                try:
                    w.__exit__(None, None, None)
                except Exception:  # noqa: BLE001
                    pass
    asyncio.run(engine.dispose())
    set_queue(None)


def tok(name):
    return mint_dev_token(f"sub-{name}", f"{name}@example.com")


def connect(tc, name="alice"):
    ws = tc.websocket_connect("/ws")
    sock = ws.__enter__()
    tc._open.append(ws)
    sock.send_json({"type": "auth", "token": tok(name)})
    assert sock.receive_json() == {"type": "auth.ok"}
    return ws, sock


def close(tc, ws):
    if ws in tc._open:
        tc._open.remove(ws)
        ws.__exit__(None, None, None)


def new_job(tc, name="alice"):
    """Create a project + cancelable job via the REST API; returns (project_id, job_id)."""
    h = {"Authorization": f"Bearer {tok(name)}"}
    pid = tc.post("/projects", json={"name": "P"}, headers=h).json()["id"]
    r = tc.post("/projects/" + pid + "/molecules", json={"smiles": "CCO"}, headers=h)
    assert r.status_code == 201
    from app.core.db import session_scope
    from app.models.jobs import Job

    async def mk():
        async with session_scope() as db:
            from sqlalchemy import select

            from app.models.core import User

            uid = (await db.execute(select(User.id).where(User.cognito_sub == f"sub-{name}"))).scalar_one()
            j = Job(owner_id=uid, project_id=uuid.UUID(pid), kind="purge", queue="cpu", status="queued")
            db.add(j)
            await db.flush()
            return str(j.id)

    return pid, asyncio.run(mk()) if False else tc.portal.call(mk)


def test_first_frame_must_be_a_valid_auth_or_the_socket_is_closed(ws_app):
    for first in ({"type": "resume", "last_event_id": 0}, {"type": "auth", "token": "garbage"}, {"nonsense": 1}):
        with ws_app.websocket_connect("/ws") as ws:
            ws.send_json(first)
            with pytest.raises(WebSocketDisconnect) as e:
                ws.receive_json()
            assert e.value.code == 4401


def test_auth_ok_then_malformed_and_unsupported_frames_get_errors_not_crashes(ws_app):
    ws, s = connect(ws_app)
    s.send_json({"type": "bogus"})
    assert s.receive_json()["code"] == "bad_frame"
    s.send_json({"type": "chat.send", "text": ""})
    assert s.receive_json()["code"] == "bad_frame"
    s.send_json({"type": "pong"})  # accepted silently
    s.send_json({"type": "job.subscribe", "job_id": str(uuid.uuid4())})
    err = s.receive_json()
    assert err["code"] == "not_found"
    close(ws_app, ws)


def test_a_user_cannot_subscribe_to_or_cancel_another_users_job(ws_app):
    _, jid = new_job(ws_app, "alice")
    ws, s = connect(ws_app, "eve")
    s.send_json({"type": "job.subscribe", "job_id": jid})
    assert s.receive_json()["code"] == "not_found"  # indistinguishable from "no such job"
    s.send_json({"type": "job.cancel", "job_id": jid})
    assert s.receive_json()["code"] == "not_found"
    close(ws_app, ws)
    ws2, s2 = connect(ws_app, "alice")
    s2.send_json({"type": "job.subscribe", "job_id": jid})
    first = s2.receive_json()
    assert first["type"] == "job.progress" and first["job_id"] == jid and first["status"] == "queued"
    close(ws_app, ws2)


def test_job_events_reach_the_owners_socket_and_resume_replays_what_was_missed(ws_app):
    _, jid = new_job(ws_app, "alice")
    ws, s = connect(ws_app, "alice")
    s.send_json({"type": "job.cancel", "job_id": jid})  # emits job.done through the real service + hub
    done = s.receive_json()
    assert done["type"] == "job.done" and done["job_id"] == jid and done["status"] == "cancelled" and isinstance(done["event_id"], int)
    close(ws_app, ws)
    # the client was away: reconnect and replay everything after the last event it saw
    ws2, s2 = connect(ws_app, "alice")
    s2.send_json({"type": "resume", "last_event_id": 0})
    replayed = s2.receive_json()
    assert replayed["type"] == "job.done" and replayed["event_id"] == done["event_id"]
    s2.send_json({"type": "resume", "last_event_id": done["event_id"]})
    s2.send_json({"type": "pong"})
    close(ws_app, ws2)
    ws3, s3 = connect(ws_app, "eve")  # another user's events are never replayed to me
    s3.send_json({"type": "resume", "last_event_id": 0})
    s3.send_json({"type": "job.subscribe", "job_id": jid})
    assert s3.receive_json()["code"] == "not_found"
    close(ws_app, ws3)


def test_per_connection_rate_limit(ws_app, monkeypatch):
    from app.config import get_settings

    monkeypatch.setattr(get_settings(), "ws_rate_limit_per_minute", 5)
    ws, s = connect(ws_app)
    for _ in range(5):
        s.send_json({"type": "pong"})
    s.send_json({"type": "pong"})
    assert s.receive_json()["code"] == "rate_limited"
    close(ws_app, ws)


def test_api_keys_can_authenticate_a_socket(ws_app):
    h = {"Authorization": f"Bearer {tok('alice')}"}
    key = ws_app.post("/api-keys", json={"name": "k"}, headers=h).json()["key"]
    with ws_app.websocket_connect("/ws") as ws:
        ws.send_json({"type": "auth", "token": key})
        assert ws.receive_json() == {"type": "auth.ok"}


def test_ask_ai_and_discovery_handlers_are_registered_on_the_socket():
    from app.agents import ws_handlers  # noqa: F401
    from app.routers.ws import HANDLERS

    assert {"chat.send", "chat.edit", "chat.delete", "agent.start", "agent.approve_plan", "agent.approve_step", "agent.pause", "agent.resume", "agent.stop", "agent.skip_step",
            "action.confirm", "action.reject"} <= set(HANDLERS)  # fmt: skip


_ = json


def test_two_chats_on_one_socket_answer_in_parallel_and_a_busy_chat_says_so(ws_app, monkeypatch):
    from app.agents import ws_handlers
    from app.agents.ask import AskService
    from app.agents.wiring import AskAnswer

    class SlowRunner:
        async def stream(self, ctx, session, user_text, stricter):
            yield "token", f"{user_text}:"
            await asyncio.sleep(0.6)
            yield "final", AskAnswer(text=f"{user_text} done.")

    async def allow(text):
        return True

    monkeypatch.setattr(ws_handlers, "_ask", AskService(SlowRunner(), on_topic=allow))
    ws, s = connect(ws_app)
    a, b = str(uuid.uuid4()), str(uuid.uuid4())
    s.send_json({"type": "chat.send", "session_id": a, "text": "explain molecule A"})
    s.send_json({"type": "chat.send", "session_id": b, "text": "explain molecule B"})
    s.send_json({"type": "chat.send", "session_id": a, "text": "again"})  # same chat while it is answering
    frames = []
    while sum(1 for f in frames if f["type"] == "chat.done" and "text" in f) < 2:
        frames.append(s.receive_json())
    tokens = [f["session_id"] for f in frames if f["type"] == "chat.token"]
    first_done = next(i for i, f in enumerate(frames) if f["type"] == "chat.done")
    # both chats started streaming before either finished: they ran side by side, not one after the other
    assert set(tokens) == {a, b} and all(i < first_done for i, f in enumerate(frames) if f["type"] == "chat.token")
    busy = [f for f in frames if f["type"] == "chat.error"]
    assert busy and busy[0]["session_id"] == a and busy[0]["code"] == "busy"
    done = {f["session_id"]: f["text"] for f in frames if f["type"] == "chat.done" and "text" in f}
    assert done == {a: "explain molecule A done.", b: "explain molecule B done."}  # no cross-talk between chats
    close(ws_app, ws)
