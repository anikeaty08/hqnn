"""Append-only audit log, written in the same transaction as the change it records
(data-model.md "The audit log"). Agent actions are attributed to the agent run."""

from __future__ import annotations

import uuid
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.models.base import utcnow
from app.models.support import AuditLog


def snapshot(obj: Any, fields: tuple[str, ...]) -> dict:
    out = {}
    for f in fields:
        v = getattr(obj, f, None)
        out[f] = str(v) if isinstance(v, uuid.UUID) or hasattr(v, "isoformat") else v
    return out


async def record(
    db: AsyncSession, actor_id: uuid.UUID | None, entity_type: str, entity_id: uuid.UUID | None, action: str,
    before: dict | None = None, after: dict | None = None, actor_kind: str = "user",
) -> None:
    db.add(AuditLog(actor_id=actor_id, actor_kind=actor_kind, entity_type=entity_type, entity_id=entity_id,
                    action=action, before=before, after=after, at=utcnow()))  # fmt: skip


async def record_standalone(actor_id, entity_type: str, entity_id, action: str, after: dict | None = None, actor_kind: str = "user") -> None:
    """Audit row in its own transaction (for events outside a request transaction, e.g. a blocked chat turn)."""
    from app.core.db import session_scope

    async with session_scope() as db:
        await record(db, actor_id, entity_type, entity_id, action, after=after, actor_kind=actor_kind)
