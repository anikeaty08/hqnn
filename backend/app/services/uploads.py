"""Uploads (docs/design/upload-validation.md): presigned POST straight to S3 → complete → validate
(inline when small, a job when large) → report → user confirms → screening job.

The API never streams the file body; it records the upload and validates from the stored object."""

from __future__ import annotations

import asyncio
import hashlib
import uuid
from datetime import timedelta
from pathlib import PurePath

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.chem.upload_validation import ALLOWED_EXT, Limits, Report, validate_upload
from app.clients.storage import Storage, get_storage
from app.config import get_settings
from app.core.deps import require_project
from app.core.errors import Conflict, Invalid, NotFound
from app.models.base import utcnow
from app.models.jobs import Upload, UploadIssue
from app.services import audit
from app.services.jobs import JobService


def upload_key(project_id: uuid.UUID, upload_id: uuid.UUID, filename: str) -> str:
    safe = "".join(c if c.isalnum() or c in "._-" else "_" for c in PurePath(filename).name)[:120]
    return f"uploads/{project_id}/{upload_id}/{safe}"


class UploadService:
    def __init__(self, db: AsyncSession, storage: Storage | None = None):
        self.db = db
        self.storage = storage or get_storage()
        self.s = get_settings()

    async def start(self, user_id: uuid.UUID, project_id: uuid.UUID, filename: str, size_bytes: int | None = None) -> tuple[Upload, dict]:
        """Issue a presigned POST with the size limit in its policy (stage 1 is enforced before upload)."""
        await require_project(self.db, user_id, project_id, "editor")
        ext = PurePath(filename).suffix.lower()
        if ext not in ALLOWED_EXT:
            raise Invalid(f"{ext or 'no extension'} is not supported; use .csv, .tsv, .sdf or .smi", details={"code": "bad_extension"})
        if size_bytes is not None and size_bytes > self.s.max_upload_bytes:
            raise Invalid(f"file is {size_bytes / 1e6:.1f} MB; the limit is {self.s.max_upload_bytes / 1e6:.0f} MB", details={"code": "too_large"})
        up = Upload(user_id=user_id, project_id=project_id, filename=filename, s3_key="", status="pending")
        self.db.add(up)
        await self.db.flush()
        up.s3_key = upload_key(project_id, up.id, filename)
        return up, self.storage.presign_post(up.s3_key, self.s.max_upload_bytes)

    async def _get(self, user_id: uuid.UUID, upload_id: uuid.UUID) -> Upload:
        up = (await self.db.execute(select(Upload).where(Upload.id == upload_id, Upload.user_id == user_id))).scalar_one_or_none()
        if up is None:
            raise NotFound("upload not found")
        return up

    async def complete(self, user_id: uuid.UUID, upload_id: uuid.UUID, smiles_column: str | None = None) -> tuple[Upload, Report | None]:
        """Browser reports the upload finished. Small files validate inline (≤ 5,000 rows); larger
        ones become a validation job on a CPU worker that reports progress over the WebSocket."""
        up = await self._get(user_id, upload_id)
        if up.status not in ("pending", "uploaded", "failed", "validated"):
            raise Conflict(f"upload is {up.status}")
        size = await self.storage.size(up.s3_key)
        if size is None:
            raise Invalid("the file has not been uploaded yet")
        if size > self.s.max_upload_bytes:  # defence in depth if the presign policy was bypassed
            await self.storage.delete(up.s3_key)
            raise Invalid("file exceeds the size limit", details={"code": "too_large"})
        data = await self.storage.get(up.s3_key)
        up.size_bytes, up.sha256, up.smiles_column = size, hashlib.sha256(data).hexdigest(), smiles_column
        up.status = "uploaded"
        approx_rows = data.count(b"\n")
        if approx_rows <= self.s.inline_validation_rows:
            report = await asyncio.to_thread(validate_upload, data, up.filename, smiles_column, None, Limits(self.s.max_upload_bytes, self.s.max_upload_rows))  # off the event loop
            await self.store_report(up, report)
            return up, report
        job = await JobService(self.db).create(user_id, "validation", {"upload_id": str(up.id), "smiles_column": smiles_column},
                                               project_id=up.project_id, idempotency_key=f"validate:{up.id}:{up.sha256}:{smiles_column or ''}")  # fmt: skip
        up.status, up.validation_job_id = "validating", job.id
        return up, None

    async def store_report(self, up: Upload, report: Report) -> None:
        await self.db.execute(delete(UploadIssue).where(UploadIssue.upload_id == up.id))
        for i in report.issues:
            self.db.add(UploadIssue(upload_id=up.id, row_no=i.row_no, severity=i.severity, code=i.code, message=i.message))
        up.counts = report.summary()
        up.smiles_column = report.smiles_column or up.smiles_column
        up.status = "failed" if report.fatal else "validated"
        await audit.record(self.db, up.user_id, "upload", up.id, "validate", after={"status": up.status, "valid": report.valid})

    async def report(self, user_id: uuid.UUID, upload_id: uuid.UUID, limit: int = 200) -> dict:
        up = await self._get(user_id, upload_id)
        issues = (await self.db.execute(select(UploadIssue).where(UploadIssue.upload_id == up.id).order_by(UploadIssue.row_no).limit(min(limit, 1000)))).scalars().all()
        return {"upload_id": str(up.id), "status": up.status, "filename": up.filename, "summary": up.counts,
                "issues": [{"row_no": i.row_no, "severity": i.severity, "code": i.code, "message": i.message} for i in issues]}  # fmt: skip

    async def issues_csv(self, user_id: uuid.UUID, upload_id: uuid.UUID) -> str:
        from app.core.csvsafe import write_csv

        up = await self._get(user_id, upload_id)
        rows = (await self.db.execute(select(UploadIssue).where(UploadIssue.upload_id == up.id).order_by(UploadIssue.row_no))).scalars().all()
        return write_csv(["row_no", "severity", "code", "message"], ([r.row_no, r.severity, r.code, r.message] for r in rows))

    async def confirm(self, user_id: uuid.UUID, upload_id: uuid.UUID, constraint_set_id: uuid.UUID | None = None,
                      include_warnings: bool = True, properties: list[str] | None = None) -> dict:  # fmt: skip
        """Create the screening job. Idempotent: upload id + settings is the key, so a double-click or
        a retried request creates one job, not two. Errors are never run."""
        up = await self._get(user_id, upload_id)
        await require_project(self.db, user_id, up.project_id, "editor")
        if up.status not in ("validated", "consumed"):
            raise Conflict("validate the upload first")
        valid = (up.counts or {}).get("valid", 0)
        if valid == 0:
            raise Invalid("there are no valid molecules to run")
        payload = {"upload_id": str(up.id), "constraint_set_id": str(constraint_set_id) if constraint_set_id else None,
                   "include_warnings": include_warnings, "properties": properties, "n_molecules": valid}  # fmt: skip
        key = hashlib.sha256(repr(sorted(payload.items(), key=lambda kv: kv[0])).encode()).hexdigest()[:40]
        job = await JobService(self.db).create(user_id, "batch_screen", payload, project_id=up.project_id, idempotency_key=f"screen:{key}")
        up.status = "consumed"
        return {"job_id": str(job.id), "n_molecules": valid, "est_cents": job.est_cents, "status": job.status}

    async def purge_old_raw(self) -> int:
        """Raw uploads are deleted from S3 30 days after validation; validated molecules live on."""
        cutoff = utcnow() - timedelta(days=self.s.upload_retention_days)
        rows = (await self.db.execute(select(Upload).where(Upload.created_at < cutoff, Upload.s3_key != ""))).scalars().all()
        for up in rows:
            await self.storage.delete(up.s3_key)
            up.s3_key = ""
        return len(rows)


async def mark_validation_failed(db, job_id: uuid.UUID) -> None:
    """A validation job that failed or was cancelled must not leave its upload 'validating' forever."""
    from sqlalchemy import update

    await db.execute(update(Upload).where(Upload.validation_job_id == job_id, Upload.status == "validating").values(status="failed"))
