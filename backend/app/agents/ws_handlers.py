"""WebSocket handlers for Ask AI and Discovery (realtime.md "Events"). Importing this module
registers them on the realtime router. Every handler runs as the *connection's* user: the user id
is never taken from the frame."""

from __future__ import annotations

import logging


from app.agents.ask import AskService
from app.core.errors import AppError
from app.realtime import protocol as p
from app.realtime.hub import Connection
from app.routers.ws import handler

log = logging.getLogger(__name__)
_ask: AskService | None = None


def ask_service() -> AskService:
    global _ask
    if _ask is None:
        _ask = AskService()
    return _ask


def set_ask_service(svc: AskService | None) -> None:
    global _ask
    _ask = svc


def _err(conn: Connection, exc: AppError) -> None:
    conn.offer({"type": "error", "code": exc.code, "message": exc.message})


async def _out(conn: Connection, frame: dict) -> None:
    conn.offer(frame)


@handler("chat.send")
async def chat_send(conn: Connection, f: p.ChatSend) -> None:
    try:
        await ask_service().send(conn.user_id, f.text, f.session_id, f.subject, f.project_id, lambda fr: _out(conn, fr), parent_id=f.parent_id, edit_of=f.edit_of, agent_mode=f.agent_mode, approved=f.approved)
    except AppError as exc:  # addressed to the chat it belongs to, so a parallel chat is not interrupted
        conn.offer({"type": "chat.error", "session_id": str(f.session_id) if f.session_id else None, "code": exc.code, "message": exc.message})


@handler("chat.edit")
async def chat_edit(conn: Connection, f: p.ChatEdit) -> None:
    try:
        await ask_service().edit(conn.user_id, f.message_id, f.text)
    except AppError as exc:
        _err(conn, exc)


@handler("chat.delete")
async def chat_delete(conn: Connection, f: p.ChatDelete) -> None:
    try:
        await ask_service().delete(conn.user_id, f.message_id)
    except AppError as exc:
        _err(conn, exc)
