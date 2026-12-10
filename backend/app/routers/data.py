from __future__ import annotations

import uuid

from fastapi import APIRouter, Query, Response
from pydantic import BaseModel, Field

from app.core.deps import Db, User_
from app.services.apikeys import ApiKeyService
from app.services.jobs import JobService, estimate_cents
from app.services.notifications import NotificationService
from app.services.exports import ExportService
from app.services.screening import ScreeningService
from app.services.uploads import UploadService

router = APIRouter(tags=["data"])


class StartUploadIn(BaseModel):
    project_id: uuid.UUID
    filename: str = Field(min_length=1, max_length=300)
    size_bytes: int | None = Field(default=None, ge=0)


class CompleteIn(BaseModel):
    smiles_column: str | None = Field(default=None, max_length=200)


class ConfirmIn(BaseModel):
    constraint_set_id: uuid.UUID | None = None
    include_warnings: bool = True
    properties: list[str] | None = None


def _job(j) -> dict:
    return {"id": str(j.id), "kind": j.kind, "queue": j.queue, "status": j.status, "progress_pct": j.progress_pct, "attempts": j.attempts, "est_cents": j.est_cents,
            "result": j.result, "error": j.error, "created_at": j.created_at.isoformat(), "finished_at": j.finished_at.isoformat() if j.finished_at else None}  # fmt: skip


@router.post("/uploads", status_code=201)
async def start_upload(body: StartUploadIn, user: User_, db: Db) -> dict:
    """Presigned POST straight to S3, with the size limit in the policy: the API never streams the file."""
    up, post = await UploadService(db).start(user.id, body.project_id, body.filename, body.size_bytes)
    return {"upload_id": str(up.id), "post": post}


@router.post("/uploads/{upload_id}/complete")
async def complete_upload(upload_id: uuid.UUID, body: CompleteIn, user: User_, db: Db) -> dict:
    up, report = await UploadService(db).complete(user.id, upload_id, body.smiles_column)
    return {"upload_id": str(up.id), "status": up.status, "summary": report.summary() if report else None, "validation_job_id": str(up.validation_job_id) if up.validation_job_id else None}


@router.get("/uploads/{upload_id}/report")
async def upload_report(upload_id: uuid.UUID, user: User_, db: Db, limit: int = Query(200, le=1000)) -> dict:
    return await UploadService(db).report(user.id, upload_id, limit)


@router.get("/uploads/{upload_id}/issues.csv")
async def upload_issues_csv(upload_id: uuid.UUID, user: User_, db: Db) -> Response:
    return Response(await UploadService(db).issues_csv(user.id, upload_id), media_type="text/csv", headers={"Content-Disposition": 'attachment; filename="issues.csv"'})


@router.post("/uploads/{upload_id}/confirm", status_code=202)
async def confirm_upload(upload_id: uuid.UUID, body: ConfirmIn, user: User_, db: Db) -> dict:
    """Creates the screening job; idempotent (upload id + settings), so a double-click makes one job."""
    return await UploadService(db).confirm(user.id, upload_id, body.constraint_set_id, body.include_warnings, body.properties)


@router.get("/jobs")
async def list_jobs(user: User_, db: Db, project_id: uuid.UUID | None = None, status: str | None = None, limit: int = Query(50, le=200)) -> list[dict]:
    return [_job(j) for j in await JobService(db).list(user.id, project_id, status, limit)]


@router.get("/jobs/estimate")
async def estimate(kind: str, user: User_, n_molecules: int = 0, rounds: int = 5, count: int = 100, n_ligands: int = 1) -> dict:
    """The cost shown before any job is confirmed (the same estimator for every job kind)."""
    return {"kind": kind, "est_cents": estimate_cents(kind, {"n_molecules": n_molecules, "rounds": rounds, "count": count, "n_ligands": n_ligands})}


@router.get("/jobs/{job_id}")
async def get_job(job_id: uuid.UUID, user: User_, db: Db) -> dict:
    return _job(await JobService(db).get(user.id, job_id))


@router.post("/jobs/{job_id}/cancel")
async def cancel_job(job_id: uuid.UUID, user: User_, db: Db) -> dict:
    return _job(await JobService(db).cancel(user.id, job_id))


@router.post("/jobs/{job_id}/retry", status_code=202)
async def retry_job(job_id: uuid.UUID, user: User_, db: Db) -> dict:
    return _job(await JobService(db).retry(user.id, job_id))


@router.post("/projects/{project_id}/screening/reapply")
async def reapply(project_id: uuid.UUID, constraint_set_id: uuid.UUID, user: User_, db: Db) -> list[dict]:
    """Apply a (possibly tighter) constraint set to already-screened molecules without re-running predictions."""
    return await ScreeningService(db).reapply(user.id, project_id, constraint_set_id)


@router.get("/notifications")
async def notifications(user: User_, db: Db, unread_only: bool = False) -> dict:
    svc = NotificationService(db)
    await ApiKeyService(db).warn_expiring(user.id)
    return {"unread": await svc.unread_count(user.id), "items": [{"id": str(n.id), "text": n.text, "job_id": str(n.job_id) if n.job_id else None, "read": n.read_at is not None,
                                                                  "created_at": n.created_at.isoformat()} for n in await svc.list(user.id, unread_only)]}  # fmt: skip


@router.post("/notifications/read", status_code=204)
async def mark_read(user: User_, db: Db, ids: list[uuid.UUID] | None = None) -> None:
    await NotificationService(db).mark_read(user.id, ids)


@router.get("/exports/{kind}/{resource_id}")
async def export_result(kind: str, resource_id: uuid.UUID, user: User_, db: Db, format: str = "json") -> Response:  # noqa: A002
    content, media, filename = await ExportService(db).result(user.id, kind, resource_id, format)
    return Response(content, media_type=media, headers={"Content-Disposition": f'attachment; filename="{filename}"'})
