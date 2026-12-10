"""The LangGraph graph: seven nodes in the Path's order. After each node the run is saved, and a stop request ends it."""

from __future__ import annotations

import asyncio
import logging
import uuid
from typing import TypedDict

from langgraph.graph import END, StateGraph

from app.workflow import store, summary
from app.workflow.nodes import NODES, Skip
from app.workflow.steps import IDS

log = logging.getLogger(__name__)


class State(TypedDict):
    s: dict


async def _beat(run_id: uuid.UUID) -> None:
    while True:
        await asyncio.sleep(30)
        await store.touch(run_id)


def _node(step: str, ops, run_id: uuid.UUID):
    async def run(state: State) -> State:
        s = state["s"]
        mine = s["steps"][step]
        if mine["status"] in ("done", "skipped", "failed") or s.get("stopped"):
            return state
        if await store.stop_requested(run_id):
            s["stopped"] = True
            return state
        mine["status"] = "running"
        await store.save(run_id, s)

        async def save() -> None:
            await store.save(run_id, s)

        beat = asyncio.create_task(_beat(run_id))  # a long job wait must not look like a dead run
        try:
            for attempt in (1, 2):  # a step that fails is tried once more, then skipped: the run goes on
                try:
                    await NODES[step](ops, s, save)
                    mine["status"] = "done"
                    break
                except Skip as why:
                    mine.update(status="skipped", note=str(why))
                    break
                except Exception as exc:  # noqa: BLE001
                    log.warning("workflow step %s failed (attempt %d): %s", step, attempt, exc)
                    if attempt == 2:
                        mine.update(status="failed", note=f"{type(exc).__name__}: {str(exc)[:200]}")
        finally:
            beat.cancel()
        await store.save(run_id, s)
        return {"s": s}

    return run


def build(ops, run_id: uuid.UUID):
    g = StateGraph(State)
    for step in IDS:
        g.add_node(step, _node(step, ops, run_id))
    g.set_entry_point(IDS[0])
    for a, b in zip(IDS, IDS[1:]):
        g.add_edge(a, b)
    g.add_edge(IDS[-1], END)
    return g.compile()


async def execute(ops, run_id: uuid.UUID, s: dict) -> dict:
    """Run (or carry on) the graph, then write the summary into the chat that asked for it."""
    out = await build(ops, run_id).ainvoke({"s": s})
    s = out["s"]
    stopped = bool(s.get("stopped"))
    text = summary.write(s, cancelled=stopped)
    await store.save(run_id, s, status="cancelled" if stopped else "done")
    try:
        await ops.post(text)
    except Exception:  # noqa: BLE001 - the run is saved; the summary can be read from it
        log.exception("could not post the workflow summary")
    return s
