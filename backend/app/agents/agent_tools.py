# NOTE: deliberately no `from __future__ import annotations` (the Agents SDK resolves type hints from this module).
"""The chat agent's action tools as SDK function tools, behind the permission gate (gate.py).

In "normal" mode a call that is not yet approved does not run: it raises an approval card for the user and tells
the model to stop and wait. In "auto" mode it runs. In plan mode and plain chat these tools are not offered at all."""

import json
import time
from typing import Optional

from agents import RunContextWrapper, function_tool
from pydantic import BaseModel

from app.agents import actions, gate
from app.agents.context import AppContext
from app.agents.steps import arg_summary, result_summary
from app.agents.tool_impl import _short
from app.core.errors import AppError

TITLES = {"generate_candidates": "Generate candidate molecules", "dock_molecules": "Dock molecules", "save_to_project": "Save molecules to the project",
          "screen_molecules": "Screen molecules against constraints", "train_quantum_model": "Train a quantum model", "write_report": "Write a PDF report"}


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
    if res.get("job_id") and ctx.emit is not None:  # the chat shows the job live and carries on when it finishes
        await ctx.emit("chat.job", {"job_id": res["job_id"], "what": res.get("what") or TITLES.get(name, name)})
    ctx.tool_results.append(json.dumps({k: v for k, v in res.items() if k != "message"}, default=str))
    ctx.tool_log.append({"tool": name, "args": _short(args), "detail": arg_summary(args), "result": result_summary(res), "ok": not res.get("error"), "ms": ms})
    return res


@function_tool
async def generate_candidates(ctx: RunContextWrapper[AppContext], seed_smiles: Optional[str] = None, scaffold_smiles: Optional[str] = None,
                              constraint_set_id: Optional[str] = None, count: int = 100, rounds: int = 5, constraints: Optional[str] = None) -> str:
    """Start a candidate generation job: new molecules around a seed or a kept scaffold, scored against the project's constraints. Returns a job id at once.

    Args:
        seed_smiles: SMILES of the molecule to generate analogues of.
        scaffold_smiles: SMILES of a core to keep while varying the rest (use instead of a seed).
        constraint_set_id: Optional constraint set id (rarely needed; prefer `constraints`).
        constraints: Name of the constraint set to score against: "Oral drug" (default), "Drug-like", "CNS-active", or one of the project's own. Ask the user if the choice matters.
        count: How many candidates to aim for (max 500).
        rounds: Design rounds (max 10).
    """
    return _dump(await act_call(ctx.context, "generate_candidates", {"seed_smiles": seed_smiles, "scaffold_smiles": scaffold_smiles, "constraint_set_id": constraint_set_id, "constraints": constraints, "count": count, "rounds": rounds}))


@function_tool
async def dock_molecules(ctx: RunContextWrapper[AppContext], pdb_id: str, smiles: Optional[list[str]] = None, stage: str = "shortlisted", top_k: int = 5) -> str:
    """Dock molecules into a protein structure with AutoDock Vina. Returns a job id at once.

    Args:
        pdb_id: The 4-character PDB id of the target structure.
        smiles: Molecules to dock; omit to dock the project's molecules at `stage`.
        stage: Project stage to take molecules from when smiles is omitted.
        top_k: At most this many molecules (max 20).
    """
    return _dump(await act_call(ctx.context, "dock_molecules", {"pdb_id": pdb_id, "smiles": smiles, "stage": stage, "top_k": top_k}))


@function_tool
async def save_to_project(ctx: RunContextWrapper[AppContext], smiles: list[str], stage: str = "shortlisted") -> str:
    """Save molecules to the current project and set their stage on the Discovery Board.

    Args:
        smiles: SMILES of the molecules to save (max 50).
        stage: One of new, screened, shortlisted, docked, lead.
    """
    return _dump(await act_call(ctx.context, "save_to_project", {"smiles": smiles, "stage": stage}))


class Finding(BaseModel):
    summary: str
    tool: Optional[str] = None
    facts: Optional[list[str]] = None  # short "name: value" strings
    source: Optional[str] = None


def _finding(f: "Finding") -> dict:
    facts = {}
    for item in f.facts or []:
        k, _, v = item.partition(":")
        facts[k.strip() or "value"] = v.strip() if v else k.strip()
    return {"summary": f.summary, "tool": f.tool, "facts": facts, "source": f.source}


@function_tool
async def screen_molecules(ctx: RunContextWrapper[AppContext], smiles: list[str], constraints: Optional[str] = None) -> str:
    """Screen a short list of molecules (up to 100) against a constraint set now, and save them to the project as screened. Use the Batch Screening page for big libraries.

    Args:
        smiles: SMILES of the molecules to screen.
        constraints: Constraint set name: "Oral drug" (default), "Drug-like", "CNS-active", or one of the project's own.
    """
    return _dump(await act_call(ctx.context, "screen_molecules", {"smiles": smiles, "constraints": constraints}))


@function_tool
async def train_quantum_model(ctx: RunContextWrapper[AppContext], property_key: str, qubits: int = 4, layers: int = 2, epochs: int = 20) -> str:
    """Train a quantum model (on a simulator) and a classical baseline for one property, side by side. Returns a job id at once.

    Args:
        property_key: The property to learn, e.g. "logS" or "herg"; ask the user if unsure.
        qubits: Circuit width (1-12).
        layers: Circuit depth (1-16).
        epochs: Training epochs (1-300).
    """
    return _dump(await act_call(ctx.context, "train_quantum_model", {"property_key": property_key, "qubits": qubits, "layers": layers, "epochs": epochs}))


@function_tool
async def write_report(ctx: RunContextWrapper[AppContext], title: str, summary: str, findings: list[Finding]) -> str:
    """Write a PDF report of what this conversation found, saved to the project. Use only numbers and facts that tool results in this conversation gave.

    Args:
        title: Report title.
        summary: A short narrative of the goal and the outcome.
        findings: One entry per result worth recording: a one-line summary, the tool it came from, and key facts as short strings.
    """
    return _dump(await act_call(ctx.context, "write_report", {"title": title, "summary": summary, "findings": [_finding(f) for f in findings]}))


async def ask(c: AppContext, question: str, options: list[str]) -> dict:
    opts = [o.strip()[:140] for o in options if o and o.strip()][:4]
    if len(opts) < 2:
        return {"error": "bad_arguments", "message": "give 2 to 4 options"}
    if c.emit is not None:
        await c.emit("chat.question", {"question": question.strip()[:300], "options": opts})
    c.tool_log.append({"tool": "ask_user", "args": {"question": question[:120]}, "detail": question[:120], "result": f"{len(opts)} options", "ok": True, "ms": 0})
    return {"status": "asked", "message": "The user has been shown the question with tappable answers. Write one short line introducing it, then stop and wait for their answer."}


@function_tool
async def ask_user(ctx: RunContextWrapper[AppContext], question: str, options: list[str]) -> str:
    """Ask the user one short question with 2-4 tappable answers when something that matters is missing or ambiguous. Then stop and wait.

    Args:
        question: One short question.
        options: 2 to 4 short answers the user can tap, most sensible first. Put what each means in the answer, e.g. "Oral drug: MW under 500, LogP under 5".
    """
    return _dump(await ask(ctx.context, question, options))


ASK_TOOLS = [ask_user]
ACTION_TOOLS = [generate_candidates, dock_molecules, save_to_project, screen_molecules, train_quantum_model, write_report]
