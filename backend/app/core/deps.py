"""FastAPI dependencies: current user, project access with roles."""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Annotated

from fastapi import Depends, Header, Request
from sqlalchemy import select, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.core import keypolicy
from app.core.db import get_db
from app.core.errors import Forbidden, NotFound, Unauthorized
from app.core.ratelimit import SharedLimiter
from app.core.security import hash_secret, looks_like_api_key, verify_jwt
from app.models.base import as_utc
from app.models.core import Project, ProjectMember, User
from app.models.support import ApiKey
from app.services.auth import check_session

ROLE_RANK = {"viewer": 1, "editor": 2, "owner": 3}
_api_limiter = SharedLimiter("api", get_settings().api_rate_limit_per_minute)  # one limit across every API task


@dataclass(frozen=True, slots=True)
class CurrentUser:
    id: uuid.UUID
    email: str
    via: str  # jwt | api_key
    session_id: uuid.UUID | None = None  # the sign-in session behind a password-account token


async def _upsert_user(db: AsyncSession, sub: str, email: str, name: str | None) -> User:
    user = (await db.execute(select(User).where(User.cognito_sub == sub))).scalar_one_or_none()
    if user is None:
        dialect = db.get_bind().dialect.name
        insert_for = {"postgresql": pg_insert, "sqlite": sqlite_insert}.get(dialect)
        if insert_for is not None:
            await db.execute(
                insert_for(User)
                .values(cognito_sub=sub, email=email, display_name=name)
                .on_conflict_do_nothing()
            )
            # Two requests can bootstrap the same Cognito subject concurrently (a first page load fires
            # several, plus the socket). Either unique index (subject or email) may report the clash
            # first, so any conflict is ignored and the losing request reads the winner instead of a 500.
            user = (await db.execute(select(User).where(User.cognito_sub == sub))).scalar_one_or_none()
            if user is None:  # the email belongs to a different identity
                raise Unauthorized("this email is already linked to another account")
        else:
            user = User(cognito_sub=sub, email=email, display_name=name)
            db.add(user)
            await db.flush()
    elif user.deleted_at is not None:
        raise Unauthorized("account deleted")
    return user


async def get_user(
    request: Request,
    db: Annotated[AsyncSession, Depends(get_db, scope="function")],
    authorization: Annotated[str | None, Header()] = None,
    x_api_key: Annotated[str | None, Header()] = None,
) -> CurrentUser:
    key = x_api_key or (authorization[7:] if authorization and authorization.lower().startswith("bearer hq_") else None)
    if key and looks_like_api_key(key):
        row = (
            await db.execute(select(ApiKey).where(ApiKey.key_hash == hash_secret(key), ApiKey.revoked_at.is_(None)))
        ).scalar_one_or_none()
        if row is None:
            raise Unauthorized("invalid API key")
        if row.expires_at is not None and as_utc(row.expires_at) <= datetime.now(UTC):
            raise Unauthorized("this API key has expired; create or rotate one in Settings")
        owner_deleted = (await db.execute(select(User.deleted_at).where(User.id == row.user_id))).scalar_one_or_none()
        if owner_deleted is not None:
            raise Unauthorized("invalid API key")
        await _api_limiter.check(f"key:{row.id}")  # rate-limit per API key
        if reason := keypolicy.refusal(request.method, request.url.path, row.scope, row.project_id):
            raise Forbidden(reason)
        keypolicy.bound_project.set(row.project_id)
        await db.execute(update(ApiKey).where(ApiKey.id == row.id).values(last_used_at=datetime.now(UTC), use_count=ApiKey.use_count + 1))
        return CurrentUser(row.user_id, "", "api_key")
    if not authorization or not authorization.lower().startswith("bearer "):
        raise Unauthorized("missing credentials")
    keypolicy.bound_project.set(None)
    claims = verify_jwt(authorization[7:])
    user = await _upsert_user(db, claims.sub, claims.email, claims.name)
    session_id = await check_session(db, claims.sid, user.id) if claims.sid else None
    await _api_limiter.check(f"user:{user.id}")
    request.state.user_id = user.id
    return CurrentUser(user.id, user.email, "jwt", session_id)


User_ = Annotated[CurrentUser, Depends(get_user)]
# scope="function": the transaction commits when the route returns, BEFORE the response is sent. With the
# default ("request") the commit ran after the client already had its answer, so a read sent right after
# a write could still see the old data (3 stale reads in 40 write-then-read pairs, measured).
Db = Annotated[AsyncSession, Depends(get_db, scope="function")]


async def get_role(db: AsyncSession, user_id: uuid.UUID, project_id: uuid.UUID) -> str | None:
    limit = keypolicy.bound_project.get()
    if limit is not None and limit != project_id:  # a project-limited API key sees no other project
        return None
    row = (
        await db.execute(
            select(ProjectMember.role)
            .join(Project, Project.id == ProjectMember.project_id)
            .where(ProjectMember.project_id == project_id, ProjectMember.user_id == user_id,
                   ProjectMember.accepted_at.is_not(None), Project.deleted_at.is_(None))
        )
    ).scalar_one_or_none()  # fmt: skip
    return row


async def require_project(db: AsyncSession, user_id: uuid.UUID, project_id: uuid.UUID, min_role: str = "viewer") -> str:
    """Non-members get 404 (never confirm the project exists); members lacking the role get 403."""
    role = await get_role(db, user_id, project_id)
    if role is None:
        raise NotFound("project not found")
    if ROLE_RANK[role] < ROLE_RANK[min_role]:
        raise Forbidden(f"requires {min_role} role")
    return role
