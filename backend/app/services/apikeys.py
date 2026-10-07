"""Developer API keys: stored as SHA-256 hashes and shown exactly once (security.md)."""

from __future__ import annotations

import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import Invalid, NotFound
from app.core.security import new_api_key
from app.models.base import utcnow
from app.models.support import ApiKey
from app.services import audit

MAX_KEYS = 10


class ApiKeyService:
    def __init__(self, db: AsyncSession):
        self.db = db

    async def create(self, user_id: uuid.UUID, name: str) -> tuple[ApiKey, str]:
        name = name.strip()
        if not name or len(name) > 100:
            raise Invalid("name the key (1-100 characters)")
        live = (await self.db.execute(select(ApiKey).where(ApiKey.user_id == user_id, ApiKey.revoked_at.is_(None)))).scalars().all()
        if len(live) >= MAX_KEYS:
            raise Invalid(f"at most {MAX_KEYS} active keys: revoke one first")
        full, prefix, digest = new_api_key()
        row = ApiKey(user_id=user_id, name=name, prefix=prefix, key_hash=digest)
        self.db.add(row)
        await self.db.flush()
        await audit.record(self.db, user_id, "api_key", row.id, "create", after={"name": name, "prefix": prefix})
        return row, full  # `full` is returned to the caller once and never stored

    async def list(self, user_id: uuid.UUID) -> list[ApiKey]:
        return list((await self.db.execute(select(ApiKey).where(ApiKey.user_id == user_id).order_by(ApiKey.created_at.desc()))).scalars())

    async def revoke(self, user_id: uuid.UUID, key_id: uuid.UUID) -> None:
        row = (await self.db.execute(select(ApiKey).where(ApiKey.id == key_id, ApiKey.user_id == user_id))).scalar_one_or_none()
        if row is None:
            raise NotFound("key not found")
        row.revoked_at = row.revoked_at or utcnow()
        await audit.record(self.db, user_id, "api_key", row.id, "revoke")
