from __future__ import annotations

from fastapi import APIRouter, Response
from sqlalchemy import text

from app.core.db import session_scope
from app.core.deps import Db, User_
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
            await db.execute(text("SELECT 1"))
        return {"status": "ready"}
    except Exception:  # noqa: BLE001
        response.status_code = 503
        return {"status": "unavailable"}


@router.get("/me")
async def me(user: User_) -> dict:
    return {"id": str(user.id), "email": user.email, "auth": user.via}


@router.delete("/me", status_code=204)
async def delete_account(user: User_, db: Db) -> None:
    """Everything the user owns is purged at once, and the deletion itself is logged."""
    await ProjectService(db).delete_account(user.id)
