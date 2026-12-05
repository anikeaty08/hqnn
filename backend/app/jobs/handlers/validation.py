"""Large-upload validation on a CPU worker; progress is the row count climbing."""

from __future__ import annotations

import asyncio
import uuid

from sqlalchemy import select

from app.chem.upload_validation import Limits, validate_upload
from app.config import get_settings
from app.core.db import session_scope
from app.jobs.runner import JobContext, JobCancelled, handles
from app.models.jobs import Upload
from app.services.uploads import UploadService


@handles("validation")
async def run(ctx: JobContext) -> dict:
    s = get_settings()
    upload_id = uuid.UUID(ctx.payload["upload_id"])
    async with session_scope() as db:
        up = (await db.execute(select(Upload).where(Upload.id == upload_id))).scalar_one()
        key, filename = up.s3_key, up.filename
    data = await ctx.storage.get(key)
    loop = asyncio.get_running_loop()
    last = {"t": 0}
    cancelled = {"v": False}

    def progress(done: int, total: int) -> None:  # called from the validation thread
        if done - last["t"] >= max(1, total // 50) or done == total:
            last["t"] = done
            fut = asyncio.run_coroutine_threadsafe(ctx.progress(100.0 * done / max(total, 1), {"rows_done": done, "rows_total": total}), loop)
            fut.result(timeout=30)

    def should_cancel() -> bool:
        if not cancelled["v"]:  # called from the validation thread, every few hundred rows
            try:
                cancelled["v"] = asyncio.run_coroutine_threadsafe(ctx.cancelled(), loop).result(timeout=30)
            except Exception:  # noqa: BLE001 - a failed poll must not abort validation
                pass
        return cancelled["v"]

    report = await asyncio.to_thread(
        validate_upload, data, filename, ctx.payload.get("smiles_column"), None,
        Limits(s.max_upload_bytes, s.max_upload_rows), progress, should_cancel,
    )  # fmt: skip
    await ctx.raise_if_cancelled()
    async with session_scope() as db:
        up = (await db.execute(select(Upload).where(Upload.id == upload_id))).scalar_one()
        await UploadService(db, ctx.storage).store_report(up, report)
        # Keep the valid rows next to the upload so the screening job reads them without re-validating.
    await ctx.storage.put(f"uploads/{ctx.project_id}/{upload_id}/valid.jsonl",
                          "\n".join(_row_json(r) for r in report.rows).encode(), "application/jsonl")  # fmt: skip
    return {"valid": report.valid, "errors": report.errors, "warnings": report.warnings, "upload_id": str(upload_id)}


def _row_json(r) -> str:
    import json

    return json.dumps({"row_no": r.row_no, "smiles": r.smiles, "inchikey": r.inchikey, "name": r.name, "warnings": r.warnings})


_ = JobCancelled
