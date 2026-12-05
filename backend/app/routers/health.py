from __future__ import annotations

from fastapi import APIRouter, Response
from pydantic import BaseModel, Field
from sqlalchemy import text

from app.core.db import session_scope
from app.core.deps import Db, User_
from app.core.errors import Forbidden, Invalid
from app.models.core import User
from app.services.auth import clean_name, profile
from app.services.projects import ProjectService

router = APIRouter(tags=["health"])


@router.get("/health")
async def health() -> dict:
    """Liveness: the process is up. No dependencies, so a DB blip does not restart healthy tasks."""
    return {"status": "ok"}


@router.get("/ready")
async def ready(response: Response) -> dict:
    """Readiness: can this task serve traffic (database reachable)? The ALB health check uses this."""
    try:
        async with session_scope() as db:
            await db.execute(text("SELECT 1 FROM users LIMIT 1"))  # also proves the schema is migrated
        return {"status": "ready"}
    except Exception:  # noqa: BLE001
        response.status_code = 503
        return {"status": "unavailable"}


class ProfileIn(BaseModel):
    name: str = Field(min_length=1, max_length=120)


@router.get("/me")
async def me(user: User_, db: Db) -> dict:
    row = await db.get(User, user.id)
    return {**profile(row), "auth": user.via, "session_id": str(user.session_id) if user.session_id else None}


class AlertsIn(BaseModel):
    email_alerts: bool


@router.get("/me/notifications")
async def notification_settings(user: User_, db: Db) -> dict:
    return {"email_alerts": (await db.get(User, user.id)).email_alerts}


@router.put("/me/notifications")
async def set_notification_settings(body: AlertsIn, user: User_, db: Db) -> dict:
    """Email when a long job (screening, generation, docking, training, a Discovery campaign) finishes."""
    (await db.get(User, user.id)).email_alerts = body.email_alerts
    return {"email_alerts": body.email_alerts}


@router.patch("/me")
async def update_me(body: ProfileIn, user: User_, db: Db) -> dict:
    """Change the display name (the greeting and every "by" label use it)."""
    name = clean_name(body.name)
    if not name:
        raise Invalid("Your name cannot be empty.")
    row = await db.get(User, user.id)
    row.display_name = name
    return {**profile(row), "auth": user.via}


@router.delete("/me", status_code=204)
async def delete_account(user: User_, db: Db) -> None:
    """Everything the user owns is purged at once, and the deletion itself is logged. A signed-in session only:
    a leaked API key must not be able to erase the account."""
    if user.via == "api_key":
        raise Forbidden("deleting an account needs a signed-in session, not an API key")
    await ProjectService(db).delete_account(user.id)
