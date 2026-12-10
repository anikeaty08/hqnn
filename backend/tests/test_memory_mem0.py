"""Long-term memory on mem0 (MEMORY_BACKEND=mem0). The fake below returns exactly the shapes the real
mem0 2.2 AsyncMemory returned in a live smoke test against our Postgres (results lists with id, memory,
event / score / user_id / agent_id / created_at)."""

import itertools
import uuid

import pytest

from app.agents import memory_mem0
from app.agents.memory_mem0 import Mem0Store, scope
from app.core.errors import NotFound
from tests.conftest import auth
from tests.test_api import mkproject

A, E = auth("alice"), auth("eve")


class FakeMem0:
    """Stores what it is given; 'extraction' keeps sentences that state a fact about the user."""

    def __init__(self):
        self.rows, self.added_messages, self._n = {}, [], itertools.count(1)

    async def add(self, messages, *, user_id=None, agent_id=None, metadata=None, infer=True, **kw):
        texts = [messages] if isinstance(messages, str) else [m["content"] for m in messages if m["role"] == "user"]
        self.added_messages.append((messages, user_id, agent_id, infer))
        out = []
        for t in texts:
            facts = [t] if not infer else [f"User {s.strip().rstrip('.')}" for s in t.replace("I ", "|").split("|")[1:] if s.strip()]
            for f in facts:
                mid = str(uuid.UUID(int=next(self._n)))
                self.rows[mid] = {"id": mid, "memory": f, "user_id": user_id, "agent_id": agent_id, "metadata": metadata,
                                  "created_at": f"2026-10-10T09:00:{len(self.rows):02d}+00:00"}  # fmt: skip
                out.append({"id": mid, "memory": f, "event": "ADD"})
        return {"results": out}

    async def search(self, query, *, filters=None, top_k=20, **kw):
        words = set(query.lower().split())
        hits = [{**r, "score": len(words & set(r["memory"].lower().split())) / 10} for r in self._match(filters)]
        return {"results": sorted(hits, key=lambda h: -h["score"])[:top_k]}

    async def get_all(self, *, filters=None, top_k=20, **kw):
        return {"results": self._match(filters)[:top_k]}

    async def get(self, memory_id):
        return self.rows.get(memory_id)

    async def update(self, memory_id, data=None, **kw):
        self.rows[memory_id]["memory"] = data
        return {"message": "Memory updated successfully!"}

    async def delete(self, memory_id):
        self.rows.pop(memory_id, None)
        return {"message": "Memory deleted successfully!"}

    async def delete_all(self, user_id=None, **kw):
        for k in [k for k, r in self.rows.items() if r["user_id"] == user_id]:
            del self.rows[k]
        return {"message": "Memories deleted successfully!"}

    def _match(self, filters):
        return [r for r in self.rows.values() if all(r.get(k) == v for k, v in (filters or {}).items())]


@pytest.fixture
def mem0(monkeypatch):
    fake = FakeMem0()
    monkeypatch.setattr(memory_mem0, "_client", fake)
    s = memory_mem0.get_settings().model_copy(update={"memory_backend": "mem0"})
    monkeypatch.setattr("app.config.get_settings", lambda: s)
    return fake


def test_config_targets_our_postgres_and_avoids_the_temperature_top_p_clash():
    cfg = memory_mem0.config()
    assert cfg["vector_store"]["provider"] == "pgvector" and cfg["vector_store"]["config"]["connection_string"].startswith(("postgresql://", "sqlite"))
    assert cfg["llm"]["provider"] == "litellm" and cfg["llm"]["config"]["top_p"] is None
    assert "Never store passwords" in cfg["custom_instructions"] and cfg["embedder"]["provider"] == "fastembed"
    assert scope(None) == "personal" and scope(uuid.UUID(int=7)) == f"project:{uuid.UUID(int=7)}"


async def test_an_ask_turn_feeds_mem0_only_the_users_words_in_the_chats_scope(client, users, mem0):
    from app.agents.ask import AskService
    from tests.test_ask import FakeRunner, answer

    pid = await mkproject(client)

    async def out(f):
        pass

    runner = FakeRunner([("final", answer("Noted."))], [("final", answer("Noted."))])
    svc = AskService(runner, on_topic=lambda t: _true())
    await svc.send(users["alice"], "I work on BACE-1 inhibitors.", None, None, uuid.UUID(pid), out)
    msgs, user_id, agent_id, infer = mem0.added_messages[0]
    assert msgs == [{"role": "user", "content": "I work on BACE-1 inhibitors."}] and user_id == str(users["alice"])
    assert agent_id == f"project:{pid}" and infer is True  # the assistant's reply is never given to mem0
    await svc.send(users["alice"], "What do I work on?", None, None, uuid.UUID(pid), out)
    assert "BACE-1" in runner.contexts[1][0].extra_instructions  # recalled in the same project


async def _true():
    return True


async def test_memory_routes_work_on_mem0_with_scopes_and_ownership(client, users, mem0):
    pid = await mkproject(client)
    other = await mkproject(client, headers=E, name="Eve's")
    r = await client.post("/memory", json={"fact": "Our assays run at pH 7.4", "project_id": pid}, headers=A)
    assert r.status_code == 201 and r.json()["project_name"] == "Kinases"
    fid = r.json()["id"]
    await client.post("/memory", json={"fact": "I prefer oral drugs"}, headers=A)
    assert (await client.post("/memory", json={"fact": "Eve's secret project fact", "project_id": other}, headers=A)).status_code == 404
    listed = (await client.get("/memory", headers=A)).json()
    assert {f["fact"] for f in listed} == {"Our assays run at pH 7.4", "I prefer oral drugs"}
    assert [f["fact"] for f in (await client.get(f"/memory?project_id={pid}", headers=A)).json()] == ["Our assays run at pH 7.4"]
    assert (await client.patch(f"/memory/{fid}", json={"fact": "Our assays run at pH 7.2"}, headers=A)).json()["fact"] == "Our assays run at pH 7.2"
    assert (await client.patch(f"/memory/{fid}", json={"fact": "Hijacked fact"}, headers=E)).status_code == 404  # not Eve's
    assert (await client.delete(f"/memory/{fid}", headers=E)).status_code == 404
    assert (await client.delete(f"/memory/{fid}", headers=A)).status_code == 204
    assert (await client.delete("/memory", headers=A)).status_code == 204
    assert (await client.get("/memory", headers=A)).json() == []


async def test_a_mem0_outage_never_fails_the_answer(users, mem0, monkeypatch):
    from app.agents.ask import AskService
    from tests.test_ask import FakeRunner, answer

    async def down(*a, **k):
        raise ConnectionError("pgvector unreachable")

    monkeypatch.setattr(mem0, "search", down)
    monkeypatch.setattr(mem0, "add", down)
    frames = []

    async def out(f):
        frames.append(f)

    await AskService(FakeRunner([("final", answer("Still answered."))])).send(users["alice"], "What is the LogP of aspirin?", None, None, None, out)
    assert frames[-1]["type"] == "chat.done" and frames[-1]["text"] == "Still answered."


async def test_store_level_recall_merges_personal_and_project_scopes(users, mem0):
    st = Mem0Store(mem0)
    p = uuid.uuid4()
    await st.add(users["alice"], "Prefers oral drugs under 450 Da", None)
    await st.add(users["alice"], "Project assays run at pH 7.4", p)
    await st.add(users["alice"], "Other project uses DMSO stocks", uuid.uuid4())
    got = await st.recall(users["alice"], "assays oral drugs ph", p)
    assert set(got) == {"Prefers oral drugs under 450 Da", "Project assays run at pH 7.4"}  # not the other project's fact
    with pytest.raises(NotFound):
        await st.edit(users["bob"], (await st.list(users["alice"]))[0]["id"], "taken over")


async def test_the_client_sets_a_writable_config_dir_and_no_telemetry_before_importing_mem0(monkeypatch):
    import os
    import sys
    import types

    seen = {}

    class AsyncMemory:
        @staticmethod
        def from_config(cfg):
            seen["dir"], seen["telemetry"] = os.environ.get("MEM0_DIR"), os.environ.get("MEM0_TELEMETRY")
            return object()

    monkeypatch.setitem(sys.modules, "mem0", types.SimpleNamespace(AsyncMemory=AsyncMemory))
    monkeypatch.delenv("MEM0_DIR", raising=False)
    monkeypatch.delenv("MEM0_TELEMETRY", raising=False)
    monkeypatch.setattr(memory_mem0, "_client", None)
    await memory_mem0.client()
    assert seen["dir"].endswith("mem0") and not seen["dir"].startswith("/home") and seen["telemetry"] == "False"
    assert not os.environ["HF_HOME"].startswith("/home") and not os.environ["FASTEMBED_CACHE_PATH"].startswith("/home")
