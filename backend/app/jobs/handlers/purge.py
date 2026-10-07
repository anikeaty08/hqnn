"""The nightly purge (data-model.md "Retention"): soft-deleted rows after 30 days, raw uploads after
30 days, and audit/job events older than a year archived to S3 and removed."""

from __future__ import annotations

import json
from datetime import timedelta

from sqlalchemy import delete, select

from app.core.db import session_scope
from app.jobs.runner import JobContext, handles
from app.models.base import utcnow
from app.models.jobs import JobEvent
from app.models.support import AuditLog
from app.services.projects import ProjectService
from app.services.uploads import UploadService

ARCHIVE_AFTER = timedelta(days=365)


@handles("purge")
async def run(ctx: JobContext) -> dict:
    async with session_scope() as db:
        purged = await ProjectService(db).purge_expired()
        uploads = await UploadService(db, ctx.storage).purge_old_raw()
    cutoff = utcnow() - ARCHIVE_AFTER
    archived = {"audit_log": 0, "job_events": 0}
    async with session_scope() as db:
        rows = (await db.execute(select(AuditLog).where(AuditLog.at < cutoff).limit(10000))).scalars().all()
        if rows:
            body = "\n".join(json.dumps({"id": str(r.id), "actor_id": str(r.actor_id) if r.actor_id else None, "entity_type": r.entity_type, "entity_id": str(r.entity_id) if r.entity_id else None,
                                         "action": r.action, "before": r.before, "after": r.after, "at": r.at.isoformat()}) for r in rows)  # fmt: skip
            await ctx.storage.put(f"archive/audit/{utcnow():%Y%m%d%H%M%S}.jsonl", body.encode(), "application/jsonl")  # archive first, then delete
            await db.execute(delete(AuditLog).where(AuditLog.id.in_([r.id for r in rows])))
            archived["audit_log"] = len(rows)
        ev = (await db.execute(select(JobEvent).where(JobEvent.created_at < cutoff).limit(10000))).scalars().all()
        if ev:
            body = "\n".join(json.dumps({"id": e.id, "user_id": str(e.user_id), "kind": e.kind, "payload": e.payload, "at": e.created_at.isoformat()}) for e in ev)
            await ctx.storage.put(f"archive/job_events/{utcnow():%Y%m%d%H%M%S}.jsonl", body.encode(), "application/jsonl")
            await db.execute(delete(JobEvent).where(JobEvent.id.in_([e.id for e in ev])))
            archived["job_events"] = len(ev)
    return {"purged": purged, "raw_uploads_deleted": uploads, "archived": archived}
