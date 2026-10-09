"""Retrosynthesis with AiZynthFinder on its isolated worker queue."""

from __future__ import annotations

import asyncio
import os
from pathlib import Path

from app.jobs.runner import JobContext, handles


def search(smiles: str, config: str, time_limit: int = 120) -> dict:
    try:
        from aizynthfinder.aizynthfinder import AiZynthFinder
    except ImportError as exc:
        raise RuntimeError("AiZynthFinder or one of its runtime dependencies failed to import") from exc
    if not Path(config).is_file():
        raise RuntimeError(f"AiZynthFinder config does not exist: {config}")
    finder = AiZynthFinder(configfile=config)
    stocks = list(finder.stock.items)
    policies = list(finder.expansion_policy.items)
    if not stocks or not policies:
        raise RuntimeError("AiZynthFinder config must define at least one stock and expansion policy")
    finder.stock.select(stocks[0])
    finder.expansion_policy.select(policies[0])
    finder.config.search.time_limit = max(15, min(int(time_limit), 600))
    finder.target_smiles = smiles
    finder.tree_search()
    finder.build_routes()
    stats = finder.extract_statistics()
    routes = finder.routes.dict_with_extra(include_scores=True)[:5]
    return {"solved": bool(stats.get("is_solved")), "n_routes": len(finder.routes), "top_score": stats.get("top_score"), "routes": routes}


@handles("retrosynthesis")
async def run(ctx: JobContext) -> dict:
    config = os.environ.get("AIZYNTH_CONFIG")
    if not config:
        raise RuntimeError("AIZYNTH_CONFIG is not set on this worker")
    if not Path(config).is_file():
        raise RuntimeError(f"AiZynthFinder config does not exist: {config}")
    await ctx.raise_if_cancelled()
    await ctx.progress(5.0)
    out = await asyncio.to_thread(search, ctx.payload["smiles"], config, int(ctx.payload.get("time_limit", 120)))
    await ctx.raise_if_cancelled()
    await ctx.progress(100.0)
    return out
