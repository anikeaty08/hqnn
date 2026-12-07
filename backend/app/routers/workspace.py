"""The project as the home of the work: board, decisions, the guided path, Results and reopening."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Query
from pydantic import BaseModel, Field

from app.core.deps import Db, User_
from app.services.workspace.board import BoardService
from app.services.workspace.journey import JourneyService
from app.services.report.history import PredictionHistory
from app.services.workspace.results import ResultsService

router = APIRouter(tags=["workspace"])


class DecisionIn(BaseModel):
    decision: str | None = Field(default=None, pattern="^(keep|drop)$")
    reason: str | None = Field(default=None, max_length=2000)


class SaveRunIn(BaseModel):
    project_id: uuid.UUID
    label: str | None = Field(default=None, max_length=200)


@router.get("/projects/{project_id}/board")
async def board(project_id: uuid.UUID, user: User_, db: Db) -> dict:
    return await BoardService(db).board(user.id, project_id)


@router.put("/projects/{project_id}/molecules/{molecule_id}/decision")
async def decide(project_id: uuid.UUID, molecule_id: uuid.UUID, body: DecisionIn, user: User_, db: Db) -> dict:
    pm = await BoardService(db).decide(user.id, project_id, molecule_id, body.decision, body.reason)
    return {"molecule_id": str(molecule_id), "decision": pm.decision, "decision_reason": pm.decision_reason}


@router.get("/projects/{project_id}/journey")
async def journey(project_id: uuid.UUID, user: User_, db: Db) -> dict:
    return await JourneyService(db).status(user.id, project_id)


@router.get("/projects/{project_id}/results")
async def results(project_id: uuid.UUID, user: User_, db: Db, kind: str | None = None, limit: int = Query(100, ge=1, le=300)) -> list[dict]:
    return await ResultsService(db).list(user.id, project_id, kind, limit)


@router.get("/predict/runs/{run_id}")
async def reopen_prediction(run_id: uuid.UUID, user: User_, db: Db) -> dict:
    return (await PredictionHistory(db).reopen(user.id, run_id)).as_dict()


@router.post("/predict/runs/{run_id}/save", status_code=201)
async def save_prediction(run_id: uuid.UUID, body: SaveRunIn, user: User_, db: Db) -> dict:
    saved = await PredictionHistory(db).save_to_project(user.id, run_id, body.project_id, body.label)
    return {"run_id": str(saved), "project_id": str(body.project_id)}
