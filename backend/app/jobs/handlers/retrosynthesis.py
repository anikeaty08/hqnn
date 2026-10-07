"""Retrosynthesis with AiZynthFinder (CPU queue). The model files and config are provisioned in the
worker image; `AIZYNTH_CONFIG` points at the config YAML."""

from __future__ import annotations

import asyncio
import os

from app.jobs.runner import JobContext, handles


def search(smiles: str, config: str, time_limit: int = 120) -> dict:
    try:
        from aizynthfinder.aizynthfinder import AiZynthFinder
    except ImportError as exc:
        raise RuntimeError("aizynthfinder is not installed: pip install aizynthfinder") from exc
    finder = AiZynthFinder(configfile=config)
    finder.stock.select(finder.config.stock.items[0] if hasattr(finder.config.stock, "items") else "zinc")
    finder.expansion_policy.select(next(iter(finder.expansion_policy.items)))
    finder.config.search.time_limit = time_limit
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
    out = await asyncio.to_thread(search, ctx.payload["smiles"], config, int(ctx.payload.get("time_limit", 120)))
    await ctx.progress(100.0)
    return out
