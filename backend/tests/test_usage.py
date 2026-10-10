"""AI token usage: every model call is recorded by source and counted against one allowance."""

import uuid
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import select

from app.core.db import session_scope
from app.core.errors import QuotaExceeded
from app.models.ai import TokenUsage
from app.services import usage
from tests.conftest import auth


async def add(user_id, n, source="ask", ago=timedelta(0)):
    async with session_scope() as db:
        db.add(TokenUsage(user_id=user_id, model="m", source=source, tokens_in=n // 2, tokens_out=n - n // 2, created_at=datetime.now(UTC) - ago))


async def test_an_ask_turn_records_its_tokens_by_source(users):
    from app.agents.ask import AskService
    from tests.test_ask import FakeRunner, answer

    async def out(f):
        pass

    await AskService(FakeRunner([("usage", (300, 50)), ("final", answer("Fine."))])).send(users["alice"], "What is the LogP of ethanol?", None, None, None, out)
    async with session_scope() as db:
        rows = (await db.execute(select(TokenUsage))).scalars().all()
    assert [(r.source, r.tokens_in, r.tokens_out) for r in rows] == [("ask", 300, 50)] and rows[0].session_id is not None
    assert usage.current_user.get() == users["alice"]  # the relevance check in this turn records to the same user


async def test_record_ignores_empty_calls_and_unknown_users(users):
    await usage.record(None, "relevance", "m", 10, 2)
    await usage.record(users["alice"], "relevance", "m", 0, 0)
    async with session_scope() as db:
        assert (await db.execute(select(TokenUsage))).scalars().all() == []


async def test_summary_shows_percent_sources_and_thirty_days(users):
    u = users["alice"]
    await add(u, 100_000, "ask", timedelta(hours=2))
    await add(u, 25_000, "discovery", timedelta(hours=1))
    await add(u, 1_000, "relevance", timedelta(minutes=5))
    await add(u, 40_000, "ask", timedelta(days=3))  # outside the rolling day
    await add(users["bob"], 999_999, "ask")  # someone else's
    async with session_scope() as db:
        s = await usage.summary(db, u)
    assert s["day"]["used"] == 126_000 and s["day"]["limit"] == 500_000 and s["day"]["percent"] == 25.2
    assert s["day"]["by_source"] == {"ask": 100_000, "discovery": 25_000, "relevance": 1_000}
    frees = datetime.fromisoformat(s["day"]["frees_up_at"])
    assert timedelta(hours=21) < frees - datetime.now(UTC) < timedelta(hours=23)  # the oldest row in the window drops out first
    assert len(s["history"]) == 30 and s["history"][-1]["tokens"] == 126_000 and sum(d["tokens"] for d in s["history"]) == 166_000
    assert s["month"]["limit"] is None and s["month"]["percent"] is None  # no monthly allowance configured


async def test_daily_cap_and_monthly_allowance_refuse_new_calls(users, monkeypatch):
    u = users["alice"]
    await add(u, 499_000)
    await usage.check_allowance(u)  # under the cap: fine
    await add(u, 2_000)
    with pytest.raises(QuotaExceeded, match="daily"):
        await usage.check_allowance(u)
    s = usage.get_settings().model_copy(update={"daily_token_cap": 10_000_000, "monthly_token_allowance": 500_000})
    monkeypatch.setattr(usage, "get_settings", lambda: s)
    with pytest.raises(QuotaExceeded, match="monthly"):
        await usage.check_allowance(u)


async def test_discovery_planning_counts_against_the_same_allowance(users, monkeypatch):
    import sys
    import types

    from app.agents.context import AppContext
    from app.agents.planner import llm_planner

    class Choice:
        playbook, rationale = "explain", "ok"
        seed_smiles = pdb_id = property = query = top_k = None

    class Runner:
        @staticmethod
        async def run(agent, text, context, max_turns):
            u = types.SimpleNamespace(input_tokens=1200, output_tokens=80)
            return types.SimpleNamespace(final_output=Choice(), context_wrapper=types.SimpleNamespace(usage=u))

    monkeypatch.setitem(sys.modules, "agents", types.SimpleNamespace(Runner=Runner))
    monkeypatch.setattr("app.agents.wiring.build_planner_agent", lambda: None)
    monkeypatch.setattr("app.agents.planner.compose", lambda *a, **k: None)
    await llm_planner("explain BACE-1", {}, AppContext(users["alice"], None, mode="discovery"))
    async with session_scope() as db:
        rows = (await db.execute(select(TokenUsage.source, TokenUsage.tokens_in, TokenUsage.tokens_out))).all()
    assert rows == [("discovery", 1200, 80)]
    await add(users["alice"], 600_000)
    with pytest.raises(QuotaExceeded):
        await llm_planner("explain BACE-1", {}, AppContext(users["alice"], None, mode="discovery"))


async def test_usage_endpoint(client, users):
    await add(users["alice"], 50_000)
    r = await client.get("/usage", headers=auth("alice"))
    assert r.status_code == 200 and r.json()["day"]["percent"] == 10.0
    assert (await client.get("/usage")).status_code == 401


_ = uuid


def test_both_agents_ask_the_model_provider_for_token_counts():
    """Without include_usage a streamed call reports zero tokens, so the meter and the allowance read ~0."""
    pytest.importorskip("agents")
    from app.agents.wiring import build_ask_agent, build_planner_agent

    for agent in (build_ask_agent(lambda *a: None), build_planner_agent()):
        assert agent.model_settings.include_usage is True, agent.name
