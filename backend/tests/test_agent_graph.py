"""The agent: the LangGraph loop, pausing for tokens, the queue, and messages sent while it works. A scripted model stands in
for the provider, so the whole thing runs with no network."""

import asyncio
import json
import uuid
from datetime import timedelta

import pytest
from sqlalchemy import select

from app.agents import paused, progress
from app.agents.ask import AskService
from app.agents.context import AppContext
from app.agents.graph.loop import Run, run_graph
from app.agents.graph.runner import LangGraphRunner
from app.agents.tooling import RunContextWrapper, function_tool
from app.core.db import session_scope
from app.core.errors import QuotaExceeded
from app.models.ai import AgentPause, ChatMessage, ChatSession, TokenUsage
from app.models.base import utcnow
from app.services import usage


@function_tool
async def add(ctx: RunContextWrapper[AppContext], a: int, b: int = 1) -> str:
    """Add two numbers.

    Args:
        a: The first number.
        b: The second number.
    """
    ctx.context.tool_results.append(json.dumps({"sum": a + b}))
    ctx.context.tool_log.append({"tool": "add", "args": {"a": a}, "detail": f"{a}+{b}", "result": str(a + b), "ok": True, "ms": 1})
    return json.dumps({"sum": a + b})


def scripted(*replies):
    queue = list(replies)

    async def model(messages, tools, choice, on_token):
        reply = queue.pop(0)
        if reply.get("content"):
            await on_token(reply["content"])
        return {"tool_calls": [], "usage": (10, 5), **reply}

    model.left = queue
    return model


def call(n=1, **args):
    return {"id": f"c{n}", "name": "add", "arguments": json.dumps(args)}


async def noop(*_):
    return None


def make(model, tools=None, **kw):
    ctx = AppContext(uuid.uuid4(), agent_mode=kw.pop("agent_mode", "auto"))
    return ctx, Run(ctx=ctx, tools=tools if tools is not None else {"add": add}, model=model, emit=noop, on_token=noop, system="s", **kw)


# ---------------- the tool wrapper ----------------
def test_a_tool_schema_comes_from_the_hints_and_docstring_and_hides_the_context():
    spec = add.spec()["function"]
    assert spec["name"] == "add" and spec["description"] == "Add two numbers."
    props = spec["parameters"]["properties"]
    assert set(props) == {"a", "b"} and props["a"]["description"] == "The first number." and spec["parameters"]["required"] == ["a"]


async def test_a_bad_tool_call_comes_back_as_text_the_model_can_fix():
    out = json.loads(await add.invoke(AppContext(uuid.uuid4()), '{"b": "x"}'))
    assert out["error"] == "bad_arguments" and "add" in out["message"]
    assert json.loads(await add.invoke(AppContext(uuid.uuid4()), '{"a": 2}'))["sum"] == 3  # the default for b is used


# ---------------- the loop ----------------
async def test_the_loop_runs_tools_until_the_model_answers():
    model = scripted({"tool_calls": [call(1, a=1, b=2)]}, {"tool_calls": [call(2, a=3, b=4)]}, {"content": "The sums are 3 and 7."})
    ctx, run = make(model)
    st = await run_graph(run, [{"role": "user", "content": "add things"}])
    assert st["status"] == "done" and st["final"] == "The sums are 3 and 7." and st["steps"] == 3 and len(ctx.tool_log) == 2
    assert (st["usage_in"], st["usage_out"]) == (30, 15)


async def test_auto_mode_is_sent_back_to_work_while_its_task_list_is_open():
    model = scripted({"content": "I will start on the second step."}, {"content": "All steps are done."})
    ctx, run = make(model, max_nudges=1)  # one nudge: the scripted model never marks the plan done
    ctx.plan = [{"text": "step one", "status": "done"}, {"text": "step two", "status": "doing"}]
    st = await run_graph(run, [{"role": "user", "content": "go"}])
    assert st["nudges"] == 1 and st["final"] == "All steps are done." and not model.left


async def test_normal_mode_and_plain_chat_are_not_nudged():
    ctx, run = make(scripted({"content": "Here is the plan."}), agent_mode="normal", max_nudges=0)
    ctx.plan = [{"text": "step", "status": "pending"}]
    st = await run_graph(run, [{"role": "user", "content": "go"}])
    assert st["nudges"] == 0 and st["final"] == "Here is the plan."


async def test_a_run_that_never_ends_stops_at_the_step_cap_with_a_plain_message():
    model = scripted(*[{"tool_calls": [call(i, a=i)]} for i in range(10)])
    _, run = make(model, max_steps=3)
    st = await run_graph(run, [{"role": "user", "content": "go"}])
    assert st["status"] == "max_steps" and "ran out of steps" in st["final"] and st["steps"] == 4


async def test_the_budget_is_checked_before_every_model_call_and_pauses_the_run():
    calls = {"n": 0}

    async def check():
        calls["n"] += 1
        if calls["n"] == 2:
            raise QuotaExceeded("daily AI token limit reached")

    async def frees():
        return utcnow() + timedelta(hours=3)

    model = scripted({"tool_calls": [call(1, a=1)]}, {"content": "never reached"})
    _, run = make(model, check_budget=check, frees_at=frees)
    st = await run_graph(run, [{"role": "user", "content": "go"}])
    assert st["status"] == "paused" and "limit" in st["pause_reason"] and st["resume_at"] and len(model.left) == 1


async def test_what_the_user_wrote_meanwhile_is_read_at_the_next_step():
    sent = []

    async def pull():
        return ["also dock twenty more"] if not sent and not sent.append(1) else []

    seen = []

    async def model(messages, tools, choice, on_token):
        seen.append(messages[-1]["content"])
        return {"content": "ok", "tool_calls": [call(1, a=1)] if len(seen) == 1 else [], "usage": (1, 1)}

    _, run = make(model, pull_inbox=pull)
    await run_graph(run, [{"role": "user", "content": "go"}])
    assert "also dock twenty more" in seen[1] and "while you were working" in seen[1]


async def test_a_message_that_arrives_while_the_last_answer_is_written_is_still_read():
    pending = [["which has an acid?"]]

    async def pull():
        return pending.pop(0) if pending else []

    seen = []

    async def model(messages, tools, choice, on_token):
        seen.append(messages[-1]["content"])
        return {"content": "answer " + str(len(seen)), "tool_calls": [], "usage": (1, 1)}

    _, run = make(model, pull_inbox=pull)
    st = await run_graph(run, [{"role": "user", "content": "go"}])
    assert len(seen) == 2 and "which has an acid?" in seen[1] and st["final"] == "answer 2"


# ---------------- in the chat service ----------------
async def send(svc, user, text, mode="auto", session_id=None):
    frames = []

    async def out(f):
        frames.append(f)

    res = await svc.send(user, text, session_id, None, None, out, agent_mode=mode)
    return res, frames


def agent_service(model, monkeypatch):
    monkeypatch.setattr("app.agents.graph.runner.toolset", lambda mode: {"add": add})
    return AskService(LangGraphRunner(model))


async def test_an_agent_turn_runs_tools_streams_and_stores_the_answer(users, monkeypatch):
    svc = agent_service(scripted({"tool_calls": [call(1, a=40, b=2)]}, {"content": "The sum is 42."}), monkeypatch)
    res, frames = await send(svc, users["alice"], "add the molecular weights 40 and 2 with the add tool")
    kinds = [f["type"] for f in frames]
    assert "chat.tool_call" in kinds and kinds[-1] == "chat.done" and frames[-1]["text"] == "The sum is 42."
    async with session_scope() as db:
        used = (await db.execute(select(TokenUsage).where(TokenUsage.user_id == users["alice"]))).scalars().all()
    assert sum(u.tokens_in for u in used) == 20  # each model call is recorded as it happens, once


async def test_an_agent_that_runs_out_of_tokens_waits_in_the_queue_and_carries_on(users, monkeypatch):
    resumed = []

    async def fake_resume(user_id, sid, mode, text):
        resumed.append((user_id, sid, mode, text))

    state = {"n": 0}
    real = usage.check_allowance

    async def allowance(user_id):
        state["n"] += 1
        if state["n"] == 3:  # the start of the turn passes; the second model call is refused
            raise QuotaExceeded("daily AI token limit reached")
        await real(user_id)

    async def frees(user_id):
        return utcnow() - timedelta(minutes=1)  # already due, so the loop picks it up now

    monkeypatch.setattr(usage, "check_allowance", allowance)
    monkeypatch.setattr(usage, "frees_at", frees)
    monkeypatch.setattr("app.agents.continuation._resume", fake_resume)
    svc = agent_service(scripted({"tool_calls": [call(1, a=1)]}, {"content": "never"}), monkeypatch)
    res, frames = await send(svc, users["alice"], "add the molecular weights and then report")
    assert res["paused"] and frames[-1]["type"] == "chat.done" and "paused" in frames[-1]["text"] and any(f["type"] == "chat.paused" for f in frames)
    async with session_scope() as db:
        row = (await db.execute(select(AgentPause))).scalar_one()
        chat = (await db.execute(select(ChatSession))).scalar_one()
    assert "add the molecular weights" in row.text and "add (1+1)" in row.text and chat.working is None  # the task and the work done are kept
    assert await paused.resume_due() == 1
    await asyncio.gather(*paused._RUNNING)
    assert resumed and resumed[0][2] == "auto" and "Carry on" in resumed[0][3]
    async with session_scope() as db:
        assert (await db.execute(select(AgentPause))).first() is None
    assert await paused.resume_due() == 0  # one resume per pause


async def test_a_message_sent_with_no_tokens_left_is_kept_and_started_later(users, monkeypatch):
    async def refuse(user_id):
        raise QuotaExceeded("daily AI token limit reached")

    monkeypatch.setattr(usage, "check_allowance", refuse)
    svc = agent_service(scripted(), monkeypatch)
    res, frames = await send(svc, users["alice"], "dock the shortlist")
    assert res["paused"] and "paused" in frames[-1]["text"]
    async with session_scope() as db:
        roles = [m.role for m in (await db.execute(select(ChatMessage).order_by(ChatMessage.created_at))).scalars()]
        assert roles == ["user", "assistant"] and (await db.execute(select(AgentPause))).scalar_one().text.count("dock the shortlist") == 1


async def test_a_plain_chat_still_refuses_when_the_allowance_is_used_up(users, monkeypatch):
    async def refuse(user_id):
        raise QuotaExceeded("daily AI token limit reached")

    monkeypatch.setattr(usage, "check_allowance", refuse)
    with pytest.raises(QuotaExceeded):
        await send(agent_service(scripted(), monkeypatch), users["alice"], "explain this molecule", mode=None)


async def test_a_message_to_a_working_agent_is_handed_to_it_not_refused(users, monkeypatch):
    seen = {}

    class Working(LangGraphRunner):
        async def stream(self, ctx, session, user_text, stricter):
            async with session_scope() as db:
                cs = (await db.execute(select(ChatSession))).scalar_one()
            res, frames = await send(AskService(LangGraphRunner(scripted())), users["alice"], "also check the hERG risk", session_id=cs.id)
            seen["res"], seen["frames"] = res, frames
            seen["inbox"] = await progress.pull_inbox(cs.id)
            seen["again"] = await progress.pull_inbox(cs.id)
            async for ev in super().stream(ctx, session, user_text, stricter):
                yield ev

    monkeypatch.setattr("app.agents.graph.runner.toolset", lambda mode: {"add": add})
    await send(AskService(Working(scripted({"content": "done"}))), users["alice"], "start screening the molecules")
    assert seen["res"] == {"session_id": seen["res"]["session_id"], "queued": True} and seen["frames"][-1]["type"] == "chat.queued"
    assert seen["inbox"] == ["also check the hERG risk"] and seen["again"] == []  # read once


async def test_the_inbox_survives_the_progress_marker_being_saved(users):
    async with session_scope() as db:
        cs = ChatSession(user_id=users["alice"], agent_mode="auto")
        db.add(cs)
        await db.flush()
        sid = cs.id
    tp = progress.TurnProgress()
    await tp.begin(sid, "go")
    assert await progress.push_inbox(sid, "one more thing")
    await tp.note("job", {"job_id": "j"}, [])  # saves the marker; it must not wipe the user's message
    assert await progress.pull_inbox(sid) == ["one more thing"]
    await tp.end()
    assert not await progress.push_inbox(sid, "nobody is working")


async def test_frees_at_is_when_enough_use_has_aged_out(users, monkeypatch):
    s = usage.get_settings().model_copy(update={"daily_token_cap": 1000})
    monkeypatch.setattr(usage, "get_settings", lambda: s)
    now = utcnow()
    async with session_scope() as db:
        for hours, n in ((20, 600), (5, 500)):
            db.add(TokenUsage(user_id=users["alice"], model="m", tokens_in=n, tokens_out=0, created_at=now - timedelta(hours=hours)))
    at = await usage.frees_at(users["alice"])
    assert abs((at - (now + timedelta(hours=4))).total_seconds()) < 5  # the 600 used 20 h ago leaves in 4 h, which gets it under 1000


def test_claude_prompts_get_cache_marks_and_other_models_do_not():
    from app.agents.graph.model import cached_tokens, with_cache_marks

    msgs = [{"role": "system", "content": "rules"}, {"role": "user", "content": "hi"}]
    out, _ = with_cache_marks("claude-opus-5-5", msgs, [])
    assert out[0]["content"][0]["cache_control"] == {"type": "ephemeral"} and out[-1]["content"][0]["cache_control"]
    assert msgs[0]["content"] == "rules"  # the caller's messages are not changed
    assert with_cache_marks("gpt-4.1", msgs, [])[0] == msgs

    class U:  # OpenAI shape
        prompt_tokens_details = type("D", (), {"cached_tokens": 900})()

    class V:  # Claude via LiteLLM
        cache_read_input_tokens = 700

    assert cached_tokens(U()) == 900 and cached_tokens(V()) == 700 and cached_tokens(object()) == 0


async def test_cached_prompt_tokens_count_a_tenth_against_the_allowance():
    from app.agents.graph.loop import Run, run_graph

    seen = []

    async def model(messages, tools, choice, on_token):
        return {"content": "done", "tool_calls": [], "usage": (1000, 50), "cached": 800}

    async def rec(tin, tout):
        seen.append((tin, tout))

    async def noop(*a, **k):
        return None

    from app.agents.context import AppContext
    ctx = AppContext.__new__(AppContext)
    ctx.plan, ctx.agent_mode = [], "normal"
    await run_graph(Run(ctx=ctx, tools={}, model=model, emit=noop, on_token=noop, system="s", record_usage=rec), [{"role": "user", "content": "hi"}])
    assert seen == [(280, 50)]  # 200 uncached + 800 / 10
