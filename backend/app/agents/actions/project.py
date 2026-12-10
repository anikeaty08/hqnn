"""Actions on the project itself: its goal and written reports."""

from __future__ import annotations

from app.agents.actions.common import _project
from app.agents.context import AppContext
from app.core.db import session_scope
from app.core.deps import require_project
from app.core.errors import Invalid


async def set_project_goal(ctx: AppContext, goal: str) -> dict:
    """Write down what the team is looking for; every later chat in the project reads it."""
    from app.services.projects import ProjectService

    pid = _project(ctx)
    if not goal.strip():
        raise Invalid("say what the goal is")
    async with session_scope() as db:
        await require_project(db, ctx.user_id, pid, "editor")
        await ProjectService(db).update(ctx.user_id, pid, None, None, goal=goal[:2000])
        return {"status": "done", "goal": goal[:2000]}


async def write_report(ctx: AppContext, title: str, summary: str, findings: list[dict]) -> dict:
    """Write a PDF report of what this conversation found, saved to the project."""
    from app.services.reports import ReportService

    pid = _project(ctx)
    if not summary.strip() and not findings:
        raise Invalid("a report needs a summary or findings")
    async with session_scope() as db:
        await require_project(db, ctx.user_id, pid, "editor")
        rep = await ReportService(db).chat_report(ctx.user_id, pid, title, summary, findings)
        return {"status": "done", "report_id": str(rep.id), "title": rep.title, "where": "saved to the project; open it from the project's Results tab"}
