"""Agentic Discovery: goal → plan → rows → a step loop with approval gates and a budget cap
(docs/design/ai-agents.md, diagram agentic-discovery).

The plan rows *are* the plan, so resuming is just "take the first step that is not done". The run is
a job, but it holds no worker while it waits: it *parks* (JobParked) on an approval or a child job
and is re-queued by whatever finishes the wait."""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from typing import Protocol

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.agents.catalog import JOB_TOOLS, TOOLS
from app.agents.playbooks import DiscoveryPlan, PlanError, compose, heuristic_playbook
from app.config import get_settings
from app.core.deps import require_project
from app.core.errors import Conflict, Invalid, NotFound
from app.jobs.runner import JobParked, requeue_parked
from app.models.ai import AgentRun, AgentStep
from app.models.base import utcnow
from app.models.jobs import Job
from app.realtime.events import emit
from app.services import audit
from app.services.jobs import JobService

ACTIVE = ("running", "waiting_approval", "parked_budget", "paused")
TERMINAL = ("finished", "stopped", "failed")
MAX_NO_PROGRESS = 2  # a step that twice returns nothing useful ends the run with what it has


@dataclass(slots=True)
class StepOutcome:
    status: str  # done | job | failed
    summary: str = ""
    result_ref: dict = field(default_factory=dict)
    actual_cents: int = 0
    child_job_id: uuid.UUID | None = None
    useful: bool = True


class StepExecutor(Protocol):
    async def execute(self, db: AsyncSession, run: AgentRun, step: AgentStep) -> StepOutcome: ...


class DiscoveryService:
    """Everything the user can do to a campaign. Used by the WebSocket handlers and the REST API."""

    def __init__(self, db: AsyncSession):
        self.db = db

    # ---- goal → plan ------------------------------------------------------------------------
    async def propose(self, user_id: uuid.UUID, project_id: uuid.UUID, goal: str, budget_cents: int, params: dict | None = None,
                      playbook: str | None = None, constraint_set_id: uuid.UUID | None = None, planner=None) -> tuple[AgentRun, DiscoveryPlan]:  # fmt: skip
        """The planner returns a plan; it does not act. The rows are stored as `awaiting_plan_approval`
        so a reconnect or a closed tab does not lose it."""
        await require_project(self.db, user_id, project_id, "editor")
        goal = goal.strip()
        if len(goal) < 3:
            raise Invalid("describe the goal")
        params = dict(params or {})
        if constraint_set_id:
            params.setdefault("constraint_set_id", str(constraint_set_id))
        chosen, rationale = playbook, ""
        if chosen is None and planner is not None:
            chosen, params, rationale = await planner(goal, params)
        chosen = chosen or heuristic_playbook(goal, params)
        try:
            plan = compose(goal, chosen, params, get_settings().discovery_max_steps)
        except PlanError as exc:
            raise Invalid(str(exc)) from exc
        plan.rationale = rationale
        if plan.est_cents > budget_cents:
            plan.warnings.append(f"estimated cost {plan.est_cents}¢ exceeds the budget of {budget_cents}¢: raise it or drop a step")
        run = AgentRun(user_id=user_id, project_id=project_id, goal=goal, playbook=chosen, status="awaiting_plan_approval", budget_cents=budget_cents,
                       constraint_set_id=constraint_set_id)  # fmt: skip
        self.db.add(run)
        await self.db.flush()
        for i, s in enumerate(plan.steps, start=1):
            self.db.add(AgentStep(agent_run_id=run.id, step_no=i, tool=s.tool, args=s.args, summary=s.summary, needs_approval=s.needs_approval,
                                  est_cents=s.est_cents, est_seconds=s.est_seconds, status="pending"))  # fmt: skip
        await audit.record(self.db, user_id, "agent_run", run.id, "propose", after={"playbook": chosen, "steps": len(plan.steps)}, actor_kind="agent")
        await emit(self.db, user_id, "agent.plan", {"run_id": str(run.id), **plan.as_dict()})
        return run, plan

    async def _run(self, user_id: uuid.UUID, run_id: uuid.UUID, lock: bool = False) -> AgentRun:
        q = select(AgentRun).where(AgentRun.id == run_id, AgentRun.user_id == user_id)
        run = (await self.db.execute(q.with_for_update() if lock and self.db.bind.dialect.name == "postgresql" else q)).scalar_one_or_none()
        if run is None:
            raise NotFound("run not found")
        return run

    async def approve_plan(self, user_id: uuid.UUID, run_id: uuid.UUID, drop_steps: list[int] | None = None, budget_cents: int | None = None) -> AgentRun:
        """The user may drop a step, change a number, or raise the budget before anything runs.
        Approving writes the plan as it now stands and enqueues the run as a job."""
        run = await self._run(user_id, run_id, lock=True)
        if run.status != "awaiting_plan_approval":
            raise Conflict(f"run is {run.status}")
        steps = (await self.db.execute(select(AgentStep).where(AgentStep.agent_run_id == run.id).order_by(AgentStep.step_no))).scalars().all()
        for s in steps:
            if s.step_no in (drop_steps or []):
                s.status, s.summary = "skipped", (s.summary or "") + " (dropped by you)"
        if budget_cents is not None:
            run.budget_cents = budget_cents
        remaining = [s for s in steps if s.status != "skipped"]
        if not remaining:
            raise Invalid("every step was dropped")
        if sum(s.est_cents for s in remaining) > run.budget_cents:
            raise Invalid("the plan's estimated cost is over the budget: raise the budget or drop a step", details={"est_cents": sum(s.est_cents for s in remaining)})
        job = await JobService(self.db).create(user_id, "agent_run", {"run_id": str(run.id)}, project_id=run.project_id, idempotency_key=f"agent:{run.id}")
        run.job_id, run.status = job.id, "running"
        await audit.record(self.db, user_id, "agent_run", run.id, "approve_plan", after={"budget_cents": run.budget_cents})
        return run

    async def approve_step(self, user_id: uuid.UUID, step_id: uuid.UUID) -> AgentStep:
        """An approval gate is just `status='waiting_approval'` until `approved_by` is set."""
        step = (await self.db.execute(select(AgentStep).where(AgentStep.id == step_id))).scalar_one_or_none()
        if step is None:
            raise NotFound("step not found")
        run = await self._run(user_id, step.agent_run_id)
        if step.status != "waiting_approval":
            raise Conflict("this step is not waiting for approval")
        step.approved_by, step.approved_at, step.status = user_id, utcnow(), "pending"
        if run.status == "waiting_approval":
            run.status = "running"
        await audit.record(self.db, user_id, "agent_step", step.id, "approve", after={"tool": step.tool, "est_cents": step.est_cents})
        if run.job_id:
            await requeue_parked(self.db, run.job_id)
        return step

    async def control(self, user_id: uuid.UUID, run_id: uuid.UUID, action: str) -> AgentRun:
        run = await self._run(user_id, run_id, lock=True)
        if run.status in TERMINAL:
            return run
        if action == "pause":
            run.status = "paused"
        elif action == "resume":
            if run.status not in ("paused", "parked_budget"):
                raise Conflict(f"cannot resume a run that is {run.status}")
            run.status = "running"
            if run.job_id:
                await requeue_parked(self.db, run.job_id)
        elif action == "stop":
            run.status = "stopped"
            if run.job_id:
                await JobService(self.db).cancel(user_id, run.job_id)  # also cancels the child job of the current step
            await emit(self.db, user_id, "agent.finished", {"run_id": str(run.id), "status": "stopped"}, run.job_id)
        else:
            raise Invalid(f"unknown action {action!r}")
        await audit.record(self.db, user_id, "agent_run", run.id, action, actor_kind="user")
        return run

    async def skip_current(self, user_id: uuid.UUID, run_id: uuid.UUID) -> AgentStep | None:
        run = await self._run(user_id, run_id, lock=True)
        step = (await self.db.execute(select(AgentStep).where(AgentStep.agent_run_id == run.id, AgentStep.status.in_(("pending", "waiting_approval", "waiting_job"))).order_by(AgentStep.step_no).limit(1))).scalar_one_or_none()
        if step is None:
            return None
        if step.child_job_id:
            await JobService(self.db).cancel(user_id, step.child_job_id)
        step.status = "skipped"
        await audit.record(self.db, user_id, "agent_step", step.id, "skip")
        if run.job_id:
            await requeue_parked(self.db, run.job_id)
        return step

    async def raise_budget(self, user_id: uuid.UUID, run_id: uuid.UUID, budget_cents: int) -> AgentRun:
        run = await self._run(user_id, run_id, lock=True)
        if budget_cents <= run.budget_cents:
            raise Invalid("the new budget must be higher")
        run.budget_cents = budget_cents
        if run.status == "parked_budget":
            run.status = "running"
            if run.job_id:
                await requeue_parked(self.db, run.job_id)
        await audit.record(self.db, user_id, "agent_run", run.id, "raise_budget", after={"budget_cents": budget_cents})
        return run

    async def state(self, user_id: uuid.UUID, run_id: uuid.UUID) -> dict:
        """What the workflow tracker shows (also what a reconnect re-sends)."""
        run = await self._run(user_id, run_id)
        steps = (await self.db.execute(select(AgentStep).where(AgentStep.agent_run_id == run.id).order_by(AgentStep.step_no))).scalars().all()
        return {"run_id": str(run.id), "goal": run.goal, "playbook": run.playbook, "status": run.status, "budget_cents": run.budget_cents, "spent_cents": run.spent_cents,
                "report_id": str(run.report_id) if run.report_id else None,
                "steps": [{"id": str(s.id), "n": s.step_no, "tool": s.tool, "summary": s.summary, "status": s.status, "needs_approval": s.needs_approval, "est_cents": s.est_cents,
                           "actual_cents": s.actual_cents, "result_ref": s.result_ref, "approved_by": str(s.approved_by) if s.approved_by else None} for s in steps]}  # fmt: skip


class DiscoveryEngine:
    """The step loop. `advance` runs steps until the run parks, finishes or stops."""

    def __init__(self, db: AsyncSession, executor: StepExecutor, writer=None):
        self.db, self.executor, self.writer = db, executor, writer  # writer(db, run) -> report id

    async def advance(self, run_id: uuid.UUID, max_steps: int | None = None) -> str:
        """→ 'finished' | 'stopped' | 'parked'. Raises JobParked-equivalent via return value 'parked'."""
        max_steps = max_steps or get_settings().discovery_max_steps
        run = (await self.db.execute(select(AgentRun).where(AgentRun.id == run_id))).scalar_one()
        no_progress = 0
        while True:
            await self.db.refresh(run)
            if run.status in ("stopped", "failed"):
                return "stopped"
            if run.status == "finished":
                return "finished"
            if run.status in ("paused", "parked_budget"):
                return "parked"
            steps = (await self.db.execute(select(AgentStep).where(AgentStep.agent_run_id == run.id).order_by(AgentStep.step_no))).scalars().all()
            executed = sum(1 for s in steps if s.status in ("done", "failed"))
            step = next((s for s in steps if s.status in ("pending", "waiting_approval", "waiting_job")), None)
            if step is None or executed >= max_steps:
                return await self._finalise(run)
            if step.status == "waiting_job":
                return "parked"  # woken by the child job's completion
            if step.needs_approval and step.approved_by is None:
                step.status, run.status = "waiting_approval", "waiting_approval"
                await emit(self.db, run.user_id, "agent.approval_needed", {"run_id": str(run.id), "step": step.step_no, "step_id": str(step.id), "what": step.summary,
                                                                              "tool": step.tool, "args": step.args, "est": {"cents": step.est_cents, "seconds": step.est_seconds}}, run.job_id)  # fmt: skip
                return "parked"  # costs nothing while it waits
            if run.spent_cents + step.est_cents > run.budget_cents:  # the budget catches fifty small actions
                run.status = "parked_budget"
                await emit(self.db, run.user_id, "agent.approval_needed", {"run_id": str(run.id), "step": step.step_no, "what": "budget exhausted", "tool": step.tool,
                                                                              "est": {"cents": step.est_cents, "remaining": run.budget_cents - run.spent_cents}}, run.job_id)  # fmt: skip
                return "parked"
            step.status = "running"
            await emit(self.db, run.user_id, "agent.step", {"run_id": str(run.id), "n": step.step_no, "status": "running", "summary": step.summary}, run.job_id)
            await self.db.flush()
            try:
                out = await self.executor.execute(self.db, run, step)
            except Exception as exc:  # noqa: BLE001 - a failing tool fails the step, not the platform
                out = StepOutcome("failed", f"{type(exc).__name__}: {str(exc)[:200]}", useful=False)
            step.result_ref = out.result_ref or None
            step.summary = out.summary or step.summary
            if out.status == "job":
                step.status, step.child_job_id = "waiting_job", out.child_job_id
                run.spent_cents += step.est_cents  # reserved now; reconciled when the job finishes
                await emit(self.db, run.user_id, "agent.step", {"run_id": str(run.id), "n": step.step_no, "status": "waiting_job", "summary": step.summary}, run.job_id)
                return "parked"
            step.status = "done" if out.status == "done" else "failed"
            step.actual_cents = out.actual_cents
            run.spent_cents += out.actual_cents
            await emit(self.db, run.user_id, "agent.step", {"run_id": str(run.id), "n": step.step_no, "status": step.status, "summary": step.summary,
                                                              "actual_cents": step.actual_cents}, run.job_id)  # fmt: skip
            no_progress = no_progress + 1 if not out.useful else 0
            step.no_progress_count = no_progress
            if no_progress >= MAX_NO_PROGRESS:  # stop with what we have rather than loop
                return await self._finalise(run, "no progress")
            await self.db.flush()

    async def _finalise(self, run: AgentRun, why: str = "complete") -> str:
        """Write the AI Research Report with whatever exists, then finish."""
        if self.writer is not None and run.report_id is None:
            run.report_id = await self.writer(self.db, run)
        run.status = "finished"
        await audit.record(self.db, None, "agent_run", run.id, "finished", after={"why": why, "spent_cents": run.spent_cents}, actor_kind="agent")
        await emit(self.db, run.user_id, "agent.finished", {"run_id": str(run.id), "status": "finished", "why": why, "report_id": str(run.report_id) if run.report_id else None,
                                                              "report_url": f"/reports/{run.report_id}" if run.report_id else None}, run.job_id)  # fmt: skip
        return "finished"


_ = (Job, JOB_TOOLS, TOOLS, JobParked, ACTIVE)
