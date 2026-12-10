"""Email + password accounts and revocable sign-in sessions (AUTH_MODE dev or local).

A sign-in creates an `auth_sessions` row and a token whose `sid` claim names it. Every request
checks that row, so signing out, signing out another device, or "sign out everywhere" takes effect
on that device's next request rather than when its token would have expired."""

from __future__ import annotations

import re
import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.core.errors import Conflict, Invalid, NotFound, Unauthorized
from app.core.ratelimit import SharedLimiter
from app.core.security import hash_password, mint_session_token, verify_password
from app.models.base import as_utc, utcnow
from app.models.core import User
from app.models.support import AuthSession

EMAIL = re.compile(r"^[^\s@]+@[^\s@]+\.[^\s@]+$")
MIN_PASSWORD, MAX_PASSWORD = 8, 200
TOUCH_EVERY = timedelta(minutes=5)  # how stale `last_seen_at` may get before a request refreshes it

# Shared across API tasks, so guessing passwords cannot be spread over the load balancer's targets.
_by_email = SharedLimiter("signin_email", 10)  # sign-in attempts per email per minute
_by_ip = SharedLimiter("signin_ip", 30)  # sign-in and sign-up attempts per client address per minute


def normalise_email(email: str) -> str:
    e = (email or "").strip().lower()
    if not EMAIL.match(e) or len(e) > 254:
        raise Invalid("Enter a valid email address.")
    return e


def check_password_rules(password: str, email: str) -> None:
    if len(password) < MIN_PASSWORD:
        raise Invalid(f"Use at least {MIN_PASSWORD} characters for your password.")
    if len(password) > MAX_PASSWORD:
        raise Invalid(f"Use at most {MAX_PASSWORD} characters for your password.")
    if password.strip().lower() == email:
        raise Invalid("Your password cannot be your email address.")


def clean_name(name: str | None) -> str | None:
    n = " ".join((name or "").split())[:120]
    return n or None


class AuthService:
    def __init__(self, db: AsyncSession):
        self.db = db
        self.settings = get_settings()

    async def _by_email(self, email: str) -> User | None:
        return (await self.db.execute(select(User).where(User.email == email))).scalar_one_or_none()

    async def sign_up(self, email: str, password: str, name: str | None, ip: str | None, agent: str | None) -> dict:
        await _by_ip.check(f"ip:{ip}")
        email = normalise_email(email)
        check_password_rules(password, email)
        name = clean_name(name)
        if not name:
            raise Invalid("Tell us your name.")
        user = await self._by_email(email)
        if user is not None:
            # In dev mode the passwordless sign-in already created users; signing up with that email
            # gives the existing account a password instead of failing. Never outside dev.
            claimable = self.settings.auth_mode == "dev" and user.password_hash is None and user.deleted_at is None
            if not claimable:
                raise Conflict("An account with this email already exists. Sign in instead.")
            user.password_hash = hash_password(password)
            user.display_name = name
        else:
            user = User(cognito_sub=f"local:{uuid.uuid4()}", email=email, display_name=name, password_hash=hash_password(password))
            self.db.add(user)
            try:
                await self.db.flush()
            except IntegrityError as exc:  # a concurrent sign-up for the same email won the race
                raise Conflict("An account with this email already exists. Sign in instead.") from exc
        return await self._start(user, remember=True, ip=ip, agent=agent)

    async def sign_in(self, email: str, password: str, remember: bool, ip: str | None, agent: str | None) -> dict:
        await _by_ip.check(f"ip:{ip}")
        email = normalise_email(email)
        await _by_email.check(f"email:{email}")
        user = await self._by_email(email)
        ok = verify_password(password, user.password_hash if user else None)
        if not ok or user is None or user.deleted_at is not None:
            raise Unauthorized("Email or password is incorrect.")
        return await self._start(user, remember=remember, ip=ip, agent=agent)

    async def _start(self, user: User, remember: bool, ip: str | None, agent: str | None) -> dict:
        ttl = timedelta(days=self.settings.session_days_remember) if remember else timedelta(hours=self.settings.session_hours_default)
        now = utcnow()
        session = AuthSession(user_id=user.id, expires_at=now + ttl, last_seen_at=now, ip=(ip or "")[:64] or None,
                              user_agent=(agent or "")[:400] or None)  # fmt: skip
        self.db.add(session)
        await self.db.flush()
        exp = int((now + ttl).timestamp())
        token = mint_session_token(user.cognito_sub, user.email, user.display_name, str(session.id), exp)
        return {"token": token, "exp": exp, "session_id": str(session.id), "user": profile(user)}

    async def sessions(self, user_id: uuid.UUID, current: uuid.UUID | None) -> list[dict]:
        rows = (
            await self.db.execute(
                select(AuthSession)
                .where(AuthSession.user_id == user_id, AuthSession.revoked_at.is_(None), AuthSession.expires_at > utcnow())
                .order_by(AuthSession.last_seen_at.desc())
            )
        ).scalars().all()  # fmt: skip
        return [
            {"id": str(r.id), "created_at": r.created_at.isoformat(), "last_seen_at": r.last_seen_at.isoformat(),
             "expires_at": r.expires_at.isoformat(), "user_agent": r.user_agent, "ip": r.ip, "current": r.id == current}
            for r in rows
        ]  # fmt: skip

    async def revoke(self, user_id: uuid.UUID, session_id: uuid.UUID) -> None:
        res = await self.db.execute(
            update(AuthSession)
            .where(AuthSession.id == session_id, AuthSession.user_id == user_id, AuthSession.revoked_at.is_(None))
            .values(revoked_at=utcnow())
        )
        if res.rowcount == 0:
            raise NotFound("session not found")

    async def revoke_others(self, user_id: uuid.UUID, keep: uuid.UUID | None) -> int:
        q = update(AuthSession).where(AuthSession.user_id == user_id, AuthSession.revoked_at.is_(None))
        if keep is not None:
            q = q.where(AuthSession.id != keep)
        return (await self.db.execute(q.values(revoked_at=utcnow()))).rowcount or 0

    async def change_password(self, user_id: uuid.UUID, current: str, new: str, keep: uuid.UUID | None) -> int:
        user = await self.db.get(User, user_id)
        if user is None:
            raise NotFound("user not found")
        if user.password_hash is not None and not verify_password(current, user.password_hash):
            raise Invalid("Your current password is incorrect.")
        check_password_rules(new, user.email)
        user.password_hash = hash_password(new)
        return await self.revoke_others(user_id, keep)  # other devices must sign in with the new password


async def check_session(db: AsyncSession, sid: str, user_id: uuid.UUID) -> uuid.UUID:
    """A token's session must exist, belong to the token's user, be unrevoked and unexpired."""
    try:
        session_id = uuid.UUID(sid)
    except ValueError as exc:
        raise Unauthorized("invalid session") from exc
    row = await db.get(AuthSession, session_id)
    if row is None or row.user_id != user_id or row.revoked_at is not None:
        raise Unauthorized("You were signed out. Sign in again.")
    now = datetime.now(UTC)
    if as_utc(row.expires_at) <= now:
        raise Unauthorized("Your session expired. Sign in again.")
    if now - as_utc(row.last_seen_at) > TOUCH_EVERY:
        row.last_seen_at = now
    return session_id


def profile(user: User) -> dict:
    return {"id": str(user.id), "email": user.email, "name": user.display_name,
            "created_at": user.created_at.isoformat() if user.created_at else None,
            "has_password": user.password_hash is not None}  # fmt: skip
