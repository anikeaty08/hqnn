"""Goal → playbook choice. The LLM chooses a playbook and fills parameters; `compose` validates and
builds the plan, so the model never invents steps or tools. If the planner model is unreachable,
the caller falls back to the keyword heuristic (`playbooks.heuristic_playbook`)."""

from __future__ import annotations

import logging

from app.agents.context import AppContext
from app.agents.playbooks import PlanError, compose

log = logging.getLogger(__name__)
MERGE_KEYS = ("seed_smiles", "pdb_id", "property", "query", "top_k")


async def llm_planner(goal: str, params: dict, ctx: AppContext):
    """→ (playbook, params, rationale) or raises PlanError with a user-presentable message."""
    from agents import Runner

    from app.agents import instructions
    from app.agents.wiring import build_planner_agent

    from app.services import usage

    await usage.check_allowance(ctx.user_id)  # Discovery's planning shares the user's AI allowance with Ask AI
    agent = build_planner_agent()
    if ctx.project_id is not None:  # the same project context Ask AI gets: instructions + knowledge relevant to the goal
        from app.agents.project_context import build_project_context
        from app.core.db import session_scope

        async with session_scope() as db:
            project = await build_project_context(db, ctx.user_id, ctx.project_id, goal)
        if project is not None:
            ctx.extra_instructions += project.as_instructions()
    context_lines = {k: ("<provided>" if k.endswith("_id") else v) for k, v in params.items() if k not in ("smiles",)}
    prompt = f"Goal: {goal}\nContext available: {context_lines}"
    last_error = ""
    for attempt in range(2):
        text = prompt if not last_error else prompt + "\n" + instructions.DISCOVERY_PLAN_RETRY.format(error=last_error)
        res = await Runner.run(agent, text, context=ctx, max_turns=4)
        u = getattr(getattr(res, "context_wrapper", None), "usage", None)
        if u is not None:
            from app.config import get_settings

            await usage.record(ctx.user_id, "discovery", get_settings().bedrock_model_id, u.input_tokens, u.output_tokens)
        choice = res.final_output
        merged = dict(params)
        for k in MERGE_KEYS:
            v = getattr(choice, k, None)
            if v is not None and k not in merged:
                merged[k] = v
        try:
            compose(goal, choice.playbook, merged)  # validate only; the caller composes again
            return choice.playbook, merged, choice.rationale
        except PlanError as exc:
            last_error = str(exc)
            log.info("planner choice rejected: %s", exc)
    raise PlanError(last_error)
