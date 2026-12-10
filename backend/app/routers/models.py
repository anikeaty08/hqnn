"""The models a person can choose between (app.ml.serving.catalog)."""

from __future__ import annotations

from fastapi import APIRouter

from app.core.deps import User_
from app.ml.serving import catalog

router = APIRouter(prefix="/models", tags=["models"])


@router.get("")
async def list_models(user: User_) -> list[dict]:
    return [catalog.describe(spec) for spec in catalog.models()]
