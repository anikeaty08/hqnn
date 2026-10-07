"""PDF report generation on a CPU worker (large campaigns)."""

from __future__ import annotations

import uuid

from sqlalchemy import select

from app.core.db import session_scope
from app.jobs.runner import JobContext, handles
from app.models.ai import AgentRun
from app.services.reports import ReportService


@handles("report")
async def run(ctx: JobContext) -> dict:
    async with session_scope() as db:
        agent_run = (await db.execute(select(AgentRun).where(AgentRun.id == uuid.UUID(ctx.payload["agent_run_id"])))).scalar_one()
        rid = await ReportService(db, ctx.storage).write_agent_report(agent_run)
    return {"report_id": str(rid), "result_url": f"/reports/{rid}"}
