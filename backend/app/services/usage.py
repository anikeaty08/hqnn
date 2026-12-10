"""Token usage: every model call is recorded against the user who caused it, by source, and the
allowance is read from the same rows (security.md "per-user daily token cap").

Sources: `ask` (Ask AI turns), `relevance` (the small on-topic check), `discovery` (the planner).
Plans and prices are not decided yet, so the allowance is configuration: a rolling 24-hour cap
(`DAILY_TOKEN_CAP`) and an optional monthly allowance (`MONTHLY_TOKEN_ALLOWANCE`, 0 = none)."""

from __future__ import annotations

import logging
import uuid
from contextvars import ContextVar
from datetime import UTC, datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.core.db import session_scope
from app.core.errors import QuotaExceeded
from app.models.ai import TokenUsage

log = logging.getLogger(__name__)

# Who the model calls in this task are for. Set at the start of a turn or a planning run, so helpers deep
# in the call stack (the relevance check) can record their tokens without being passed the user.
current_user: ContextVar[uuid.UUID | None] = ContextVar("usage_user", default=None)


async def record(user_id: uuid.UUID | None, source: str, model: str, tokens_in: int, tokens_out: int, session_id: uuid.UUID | None = None) -> None:
    if user_id is None or (tokens_in or 0) + (tokens_out or 0) <= 0:
        return
    try:
        async with session_scope() as db:
            db.add(TokenUsage(user_id=user_id, session_id=session_id, model=model, source=source, tokens_in=int(tokens_in or 0), tokens_out=int(tokens_out or 0)))
    except Exception:  # noqa: BLE001 - metering must never fail the answer it measures
        log.exception("could not record token usage")


async def used_since(db: AsyncSession, user_id: uuid.UUID, since: datetime) -> int:
    total = (await db.execute(
        select(func.coalesce(func.sum(TokenUsage.tokens_in + TokenUsage.tokens_out), 0)).where(TokenUsage.user_id == user_id, TokenUsage.created_at >= since)
    )).scalar_one()  # fmt: skip
    return int(total)


async def daily_cap(db: AsyncSession, user_id: uuid.UUID) -> int:
    """The user's daily token cap: the platform default, unless their email is listed in TOKEN_CAP_OVERRIDES."""
    s = get_settings()
    if not s.token_cap_overrides:
        return s.daily_token_cap
    from app.models.core import User

    email = ((await db.execute(select(User.email).where(User.id == user_id))).scalar_one_or_none() or "").lower()
    for part in s.token_cap_overrides.split(","):
        who, _, n = part.partition("=")
        if who.strip().lower() == email and n.strip().isdigit():
            return int(n)
    return s.daily_token_cap


async def check_allowance(user_id: uuid.UUID) -> None:
    """Refuse a new model call once the rolling 24-hour cap (or the monthly allowance) is used up."""
    s = get_settings()
    now = datetime.now(UTC)
    async with session_scope() as db:
        if await used_since(db, user_id, now - timedelta(days=1)) >= await daily_cap(db, user_id):
            raise QuotaExceeded("daily AI token limit reached; it resets within 24 hours")
        if s.monthly_token_allowance and await used_since(db, user_id, _month_start(now)) >= s.monthly_token_allowance:
            raise QuotaExceeded("monthly AI token allowance used up; it resets on the 1st")


async def frees_at(user_id: uuid.UUID) -> datetime | None:
    """When the user can use the model again: the moment enough of the last 24 hours of use has aged out to get under the
    cap (or the 1st of next month if the monthly allowance is what ran out). Used to queue an agent run until then."""
    s = get_settings()
    now = datetime.now(UTC)
    times: list[datetime] = []
    async with session_scope() as db:
        cap = await daily_cap(db, user_id)
        rows = (await db.execute(
            select(TokenUsage.created_at, TokenUsage.tokens_in + TokenUsage.tokens_out).where(TokenUsage.user_id == user_id, TokenUsage.created_at >= now - timedelta(days=1)).order_by(TokenUsage.created_at)
        )).all()  # fmt: skip
        running = sum(int(n or 0) for _, n in rows)
        if running >= cap:
            for ts, n in rows:
                running -= int(n or 0)
                if running < cap:
                    times.append((ts if ts.tzinfo else ts.replace(tzinfo=UTC)) + timedelta(days=1))
                    break
        if s.monthly_token_allowance and await used_since(db, user_id, _month_start(now)) >= s.monthly_token_allowance:
            first = _month_start(now)
            times.append(first.replace(year=first.year + (first.month == 12), month=first.month % 12 + 1))
    return max(times) if times else now + timedelta(minutes=10)


def _month_start(now: datetime) -> datetime:
    return now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)


def _pct(used: int, limit: int | None) -> float | None:
    return None if not limit else round(min(100.0, 100.0 * used / limit), 1)


async def summary(db: AsyncSession, user_id: uuid.UUID) -> dict:
    """What the Settings meter shows: today's share of the cap, this month, by source, and 30 days by day."""
    s = get_settings()
    cap = await daily_cap(db, user_id)
    now = datetime.now(UTC)
    day_ago, month0, d30 = now - timedelta(days=1), _month_start(now), now - timedelta(days=30)
    rows = (await db.execute(
        select(TokenUsage.created_at, TokenUsage.source, TokenUsage.tokens_in, TokenUsage.tokens_out).where(TokenUsage.user_id == user_id, TokenUsage.created_at >= min(d30, month0))
    )).all()  # fmt: skip

    def at(ts):  # SQLite hands back naive datetimes
        return ts if ts.tzinfo else ts.replace(tzinfo=UTC)

    day = [(at(t), src, i + o) for t, src, i, o in rows if at(t) >= day_ago]
    used_day = sum(n for *_, n in day)
    used_month = sum(i + o for t, _, i, o in rows if at(t) >= month0)
    by_source: dict[str, int] = {}
    for _, src, n in day:
        by_source[src or "ask"] = by_source.get(src or "ask", 0) + n
    per_day: dict[str, int] = {}
    for t, _, i, o in rows:
        if at(t) >= d30:
            k = at(t).date().isoformat()
            per_day[k] = per_day.get(k, 0) + i + o
    days = [(now - timedelta(days=n)).date().isoformat() for n in range(29, -1, -1)]
    oldest = min((t for t, *_ in day), default=None)
    return {
        "day": {"used": used_day, "limit": cap, "percent": _pct(used_day, cap), "by_source": by_source,
                "frees_up_at": (oldest + timedelta(days=1)).isoformat() if oldest else None},
        "month": {"used": used_month, "limit": s.monthly_token_allowance or None, "percent": _pct(used_month, s.monthly_token_allowance), "since": month0.isoformat()},
        "history": [{"date": d, "tokens": per_day.get(d, 0)} for d in days],
    }  # fmt: skip
