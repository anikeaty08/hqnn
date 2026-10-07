"""Batch Screening: thousands of molecules in the background, chunked, checkpointed, cancellable.

    chunk of 500 → batched prediction → constraint evaluation → progress + NOTIFY → checkpoint to S3

A reclaim or crash resumes from the last finished chunk; molecules already stored are idempotent
(molecules are keyed on InChIKey, and the checkpoint records how many rows are done)."""

from __future__ import annotations

import json
import uuid

from app.chem.upload_validation import Limits, validate_upload
from app.config import get_settings
from app.core.db import session_scope
from app.jobs.runner import JobContext, handles
from app.services.screening import ScreeningService
from sqlalchemy import select

from app.models.jobs import Upload


async def load_rows(ctx: JobContext) -> list[dict]:
    """Valid rows from the validation job's output, or validated now if it ran inline."""
    upload_id = uuid.UUID(ctx.payload["upload_id"])
    key = f"uploads/{ctx.project_id}/{upload_id}/valid.jsonl"
    if await ctx.storage.exists(key):
        return [json.loads(ln) for ln in (await ctx.storage.get(key)).decode().splitlines() if ln]
    async with session_scope() as db:
        up = (await db.execute(select(Upload).where(Upload.id == upload_id))).scalar_one()
        s3_key, filename, col = up.s3_key, up.filename, up.smiles_column
    s = get_settings()
    rep = validate_upload(await ctx.storage.get(s3_key), filename, col, limits=Limits(s.max_upload_bytes, s.max_upload_rows))
    return [{"row_no": r.row_no, "smiles": r.smiles, "inchikey": r.inchikey, "name": r.name, "warnings": r.warnings} for r in rep.rows]


@handles("batch_screen")
async def run(ctx: JobContext) -> dict:
    s = get_settings()
    rows = await load_rows(ctx)
    if not ctx.payload.get("include_warnings", True):
        rows = [r for r in rows if not r.get("warnings")]
    cset = uuid.UUID(ctx.payload["constraint_set_id"]) if ctx.payload.get("constraint_set_id") else None
    ck = await ctx.load_checkpoint() or {"done": 0, "screened": 0, "passed": 0, "failed": 0, "skipped": []}
    ck.setdefault("screened", ck["done"])  # checkpoints written before this field existed
    total, step = len(rows), s.chunk_size
    for start in range(ck["done"], total, step):
        await ctx.raise_if_cancelled()  # cancel is checked between chunks; what's made is kept
        chunk = rows[start : start + step]
        async with session_scope() as db:
            try:
                out = await ScreeningService(db).screen_chunk(ctx.owner_id, ctx.project_id, [r["smiles"] for r in chunk], [r.get("name") for r in chunk], cset, ctx.job_id)
            except Exception as exc:  # noqa: BLE001 - bad rows are reported and skipped, the job continues
                await db.rollback()
                ck["skipped"].append({"rows": [chunk[0]["row_no"], chunk[-1]["row_no"]], "error": str(exc)[:200]})
                out = []
        ck["screened"] += len(out)  # rows in a skipped chunk are done, but not screened
        ck["passed"] += sum(1 for o in out if o.passed_hard)
        ck["failed"] += sum(1 for o in out if o.passed_hard is False)
        ck["done"] = start + len(chunk)
        await ctx.save_checkpoint(ck)
        await ctx.progress(100.0 * ck["done"] / max(total, 1), {"screened": ck["screened"], "total": total, "passed": ck["passed"], "failed": ck["failed"]})
    return {"n_screened": ck["screened"], "n_rows": total, "n_passed": ck["passed"], "n_failed": ck["failed"], "skipped_chunks": ck["skipped"], "constraint_set_id": str(cset) if cset else None}
