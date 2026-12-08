"""Running one action through the permission gate, and asking the user a question."""

# NOTE: deliberately no `from __future__ import annotations` (app.agents.tooling reads the type hints from these modules).

import json
import time

from app.agents import actions, continuation, gate
from app.agents.context import AppContext
from app.agents.steps import arg_summary, result_summary
from app.agents.tool_impl import _short
from app.core.errors import AppError

TITLES = {"generate_candidates": "Generate candidate molecules", "dock_molecules": "Dock molecules", "save_to_project": "Save molecules to the project",
          "screen_molecules": "Screen molecules against constraints", "train_quantum_model": "Train a quantum model", "write_report": "Write a PDF report",
          "find_synthesis_route": "Find a synthesis route", "sweep_quantum_model": "Run a model sweep", "decide_molecule": "Record keep or drop",
          "set_project_goal": "Set the project goal", "run_workflow": "Run the full workflow"}


def _dump(res: dict) -> str:
    return json.dumps(res, default=str)


async def act_call(ctx: AppContext, name: str, args: dict) -> dict:
    """Run one action through the gate. The result is what the model reads next."""
    t0 = time.perf_counter()
    if gate.decide(ctx.agent_mode, name, args, ctx.approved) == "ask":
        if ctx.emit is not None:
            await ctx.emit("chat.approval", {"tool": name, "title": TITLES[name], "args": _short(args), "full_args": args})
        res = {"status": "awaiting_approval", "message": "The user must approve this action first and has been asked. Tell them in one sentence what you would do, then stop. Do not call this tool again until they approve."}
    else:
        try:
            res = await actions.ACTIONS[name](ctx, **args)
        except AppError as exc:
            res = {"error": exc.code, "message": exc.message}
        except TypeError as exc:
            res = {"error": "bad_arguments", "message": str(exc)}
    ms = int((time.perf_counter() - t0) * 1000)
    if res.get("job_id") and ctx.agent_mode in ("normal", "auto"):  # the server sends this chat back to work when the job ends, with no page open
        await continuation.attach(res["job_id"], ctx.session_id)
    if res.get("job_id") and ctx.emit is not None:  # the chat shows the job live
        await ctx.emit("chat.job", {"job_id": res["job_id"], "what": res.get("what") or TITLES.get(name, name)})
    ctx.tool_results.append(json.dumps({k: v for k, v in res.items() if k != "message"}, default=str))
    ctx.tool_log.append({"tool": name, "args": _short(args), "detail": arg_summary(args), "result": result_summary(res), "ok": not res.get("error"), "ms": ms})
    return res


async def ask(c: AppContext, question: str, options: list[str]) -> dict:
    opts = [o.strip()[:140] for o in options if o and o.strip()][:4]
    if len(opts) < 2:
        return {"error": "bad_arguments", "message": "give 2 to 4 options"}
    if c.emit is not None:
        await c.emit("chat.question", {"question": question.strip()[:300], "options": opts})
    c.tool_log.append({"tool": "ask_user", "args": {"question": question[:120]}, "detail": question[:120], "result": f"{len(opts)} options", "ok": True, "ms": 0})
    return {"status": "asked", "message": "The user has been shown the question with tappable answers. Write one short line introducing it, then stop and wait for their answer."}
