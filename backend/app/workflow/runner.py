"""Starting runs, and picking one up again after the server that ran it went away."""

from __future__ import annotations

import asyncio
import logging
import uuid

from app.workflow import graph, store
from app.workflow.ops import RealOps
from app.workflow.steps import new_state

log = logging.getLogger(__name__)
_TASKS: set[asyncio.Task] = set()  # the loop holds tasks weakly: a run needs a strong reference


def _spawn(coro) -> None:
    task = asyncio.create_task(coro)
    _TASKS.add(task)
    task.add_done_callback(_TASKS.discard)


async def _go(run_id: uuid.UUID, user_id: uuid.UUID, project_id: uuid.UUID, session_id: uuid.UUID | None, state: dict) -> None:
    try:
        await graph.execute(RealOps(user_id, project_id, session_id), run_id, state)
    except Exception:
        log.exception("workflow %s crashed", run_id)


async def start(user_id: uuid.UUID, project_id: uuid.UUID, session_id: uuid.UUID | None, params: dict) -> uuid.UUID:
    state = new_state(params)
    run_id = await store.create(project_id, user_id, session_id, state)
    _spawn(_go(run_id, user_id, project_id, session_id, state))
    return run_id


async def resume_stale(stop: asyncio.Event) -> None:
    """Every few seconds: a run whose server died is taken over (one task wins) and carries on from its saved step."""
    while not stop.is_set():
        try:
            for run in await store.stale_runs():
                if await store.claim(run.id):
                    log.info("workflow %s taken over", run.id)
                    _spawn(_go(run.id, run.user_id, run.project_id, run.session_id, run.state))
        except Exception:  # noqa: BLE001
            log.warning("workflow resume pass failed", exc_info=True)
        try:
            await asyncio.wait_for(stop.wait(), timeout=20)
        except TimeoutError:
            pass
