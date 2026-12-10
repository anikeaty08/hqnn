"""Developer API keys: stored as SHA-256 hashes and shown exactly once (security.md). Each has an expiry,
a permission level and optionally one project it is limited to (app.core.keypolicy)."""

from __future__ import annotations

import uuid
from datetime import timedelta

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import require_project
from app.core.errors import Invalid, NotFound
from app.core.keypolicy import SCOPES
from app.core.security import new_api_key
from app.models.base import as_utc, utcnow
from app.models.core import Project
from app.models.support import ApiKey, Notification
from app.services import audit

MAX_KEYS = 10
DEFAULT_DAYS = 90
MAX_DAYS = 730
WARN_DAYS = 7
ROTATE_OVERLAP = timedelta(hours=24)


def status_of(key: ApiKey) -> str:
    """revoked | expired | expiring | active"""
    if key.revoked_at is not None:
        return "revoked"
    if key.expires_at is None:
        return "active"
    left = as_utc(key.expires_at) - utcnow()
    if left <= timedelta(0):
        return "expired"
    return "expiring" if left <= timedelta(days=WARN_DAYS) else "active"


class ApiKeyService:
    def __init__(self, db: AsyncSession):
        self.db = db

    async def create(self, user_id: uuid.UUID, name: str, expires_in_days: int | None = DEFAULT_DAYS, scope: str = "full",
                     project_id: uuid.UUID | None = None) -> tuple[ApiKey, str]:  # fmt: skip
        name = name.strip()
        if not name or len(name) > 100:
            raise Invalid("name the key (1-100 characters)")
        if scope not in SCOPES:
            raise Invalid(f"permission must be one of {SCOPES}")
        if expires_in_days is not None and not 1 <= expires_in_days <= MAX_DAYS:
            raise Invalid(f"expiry must be between 1 and {MAX_DAYS} days, or never")
        if project_id is not None:
            await require_project(self.db, user_id, project_id, "viewer")
        usable = [k for k in await self.list(user_id) if status_of(k) in ("active", "expiring")]
        if len(usable) >= MAX_KEYS:
            raise Invalid(f"at most {MAX_KEYS} active keys: revoke one first")
        expires = utcnow() + timedelta(days=expires_in_days) if expires_in_days else None
        return await self._issue(user_id, name, expires, scope, project_id)

    async def _issue(self, user_id, name, expires_at, scope, project_id) -> tuple[ApiKey, str]:
        full, prefix, digest = new_api_key()
        row = ApiKey(user_id=user_id, name=name, prefix=prefix, key_hash=digest, expires_at=expires_at, scope=scope, project_id=project_id)
        self.db.add(row)
        await self.db.flush()
        await audit.record(self.db, user_id, "api_key", row.id, "create",
                           after={"name": name, "prefix": prefix, "scope": scope, "expires_at": expires_at.isoformat() if expires_at else None})  # fmt: skip
        return row, full  # `full` is returned to the caller once and never stored

    async def get(self, user_id: uuid.UUID, key_id: uuid.UUID) -> ApiKey:
        row = (await self.db.execute(select(ApiKey).where(ApiKey.id == key_id, ApiKey.user_id == user_id))).scalar_one_or_none()
        if row is None:
            raise NotFound("key not found")
        return row

    async def list(self, user_id: uuid.UUID) -> list[ApiKey]:
        return list((await self.db.execute(select(ApiKey).where(ApiKey.user_id == user_id).order_by(ApiKey.created_at.desc()))).scalars())

    async def project_names(self, keys: list[ApiKey]) -> dict[uuid.UUID, str]:
        ids = {k.project_id for k in keys if k.project_id}
        if not ids:
            return {}
        return dict((await self.db.execute(select(Project.id, Project.name).where(Project.id.in_(ids)))).all())

    async def rotate(self, user_id: uuid.UUID, key_id: uuid.UUID) -> tuple[ApiKey, str]:
        """A new key with the same settings and lifetime; the old one keeps working for a day so scripts
        can be switched over without an outage."""
        old = await self.get(user_id, key_id)
        if status_of(old) in ("revoked", "expired"):
            raise Invalid("only a working key can be rotated; create a new one instead")
        expires = utcnow() + (as_utc(old.expires_at) - as_utc(old.created_at)) if old.expires_at else None
        row, full = await self._issue(user_id, old.name, expires, old.scope, old.project_id)
        cutoff = utcnow() + ROTATE_OVERLAP
        old.expires_at = min(as_utc(old.expires_at), cutoff) if old.expires_at else cutoff
        old.expiry_notified_at = utcnow()  # its ending is intended: no warning needed
        await audit.record(self.db, user_id, "api_key", old.id, "rotate", after={"replaced_by": str(row.id)})
        return row, full

    async def revoke(self, user_id: uuid.UUID, key_id: uuid.UUID) -> None:
        row = await self.get(user_id, key_id)
        row.revoked_at = row.revoked_at or utcnow()
        await audit.record(self.db, user_id, "api_key", row.id, "revoke")

    async def warn_expiring(self, user_id: uuid.UUID) -> int:
        """One notification per key as it comes within a week of expiring."""
        due = [k for k in await self.list(user_id) if status_of(k) == "expiring" and k.expiry_notified_at is None]
        for key in due:
            days = max(1, (as_utc(key.expires_at) - utcnow()).days + 1)
            self.db.add(Notification(user_id=user_id, text=f"API key “{key.name}” expires within {days} day{'s' if days > 1 else ''}. Rotate it in Settings."))
            key.expiry_notified_at = utcnow()
        return len(due)
