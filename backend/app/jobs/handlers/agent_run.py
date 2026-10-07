"""Agentic Discovery as a job: advance the step loop until it parks, finishes or stops.

Parking raises `JobParked`, so the run holds no worker while it waits on an approval or a child job
(jobs.md "Agentic Discovery runs")."""

from __future__ import annotations

import uuid

from app.agents.discovery import DiscoveryEngine
from app.agents.executor import RealExecutor
from app.core.db import session_scope
from app.jobs.runner import JobCancelled, JobContext, JobParked, handles
from app.services.reports import ReportService


async def _writer(db, run) -> uuid.UUID:
    return await ReportService(db).write_agent_report(run)


@handles("agent_run")
async def run(ctx: JobContext) -> dict:
    run_id = uuid.UUID(ctx.payload["run_id"])
    async with session_scope() as db:
        outcome = await DiscoveryEngine(db, RealExecutor(), _writer).advance(run_id)
    if await ctx.cancelled():
        raise JobCancelled
    if outcome == "parked":
        raise JobParked
    return {"run_id": str(run_id), "outcome": outcome}
