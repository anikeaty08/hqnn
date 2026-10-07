"""In-app notifications (contextual copy is produced where the job finishes: jobs/runner.notification_text)."""

from __future__ import annotations

import uuid

from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.base import utcnow
from app.models.support import Notification


class NotificationService:
    def __init__(self, db: AsyncSession):
        self.db = db

    async def list(self, user_id: uuid.UUID, unread_only: bool = False, limit: int = 50) -> list[Notification]:
        q = select(Notification).where(Notification.user_id == user_id).order_by(Notification.created_at.desc()).limit(min(limit, 200))
        if unread_only:
            q = q.where(Notification.read_at.is_(None))
        return list((await self.db.execute(q)).scalars())

    async def unread_count(self, user_id: uuid.UUID) -> int:
        return int((await self.db.execute(select(func.count()).select_from(Notification).where(Notification.user_id == user_id, Notification.read_at.is_(None)))).scalar_one())

    async def mark_read(self, user_id: uuid.UUID, ids: list[uuid.UUID] | None = None) -> int:
        q = update(Notification).where(Notification.user_id == user_id, Notification.read_at.is_(None))
        if ids:
            q = q.where(Notification.id.in_(ids))
        return (await self.db.execute(q.values(read_at=utcnow()))).rowcount or 0
