"""The shared cache: hits, expiry, failure as a miss, and the three cached call sites."""

import pytest

from app.core import cache as cache_mod
from app.core.cache import MISSING, MemoryCache, RedisCache, cached, make_key, set_cache
from app.core.errors import NotFound


async def test_memory_cache_hits_expires_and_evicts():
    now = [0.0]
    c = MemoryCache(max_items=2, clock=lambda: now[0])
    await c.set("a", {"x": 1}, ttl=10)
    assert await c.get("a") == {"x": 1}
    now[0] = 11
    assert await c.get("a") is MISSING
    for k in ("a", "b", "c"):
        await c.set(k, k, ttl=100)
    assert await c.get("a") is MISSING and await c.get("c") == "c"  # least recently used went first


async def test_keys_are_stable_and_namespaced():
    assert make_key("pubchem", "name", "aspirin") == make_key("pubchem", "name", "aspirin")
    assert make_key("pubchem", "name", "aspirin") != make_key("web_search", "name", "aspirin")
    assert make_key("p", {"b": 1, "a": 2}) == make_key("p", {"a": 2, "b": 1})


async def test_cached_runs_once_and_does_not_cache_errors():
    calls = []

    async def produce():
        calls.append(1)
        return {"v": len(calls)}

    assert await cached("t", ("k",), 60, produce) == {"v": 1}
    assert await cached("t", ("k",), 60, produce) == {"v": 1} and len(calls) == 1

    async def boom():
        raise RuntimeError("upstream down")

    for _ in range(2):
        with pytest.raises(RuntimeError):
            await cached("t", ("err",), 60, boom)


async def test_an_unreachable_redis_is_a_miss_not_an_error():
    pytest.importorskip("redis")
    set_cache(RedisCache("redis://127.0.0.1:1/0", timeout=0.05))  # nothing listens on port 1
    calls = []

    async def produce():
        calls.append(1)
        return 42

    assert await cached("t", ("k",), 60, produce) == 42
    assert await cached("t", ("k",), 60, produce) == 42 and len(calls) == 2  # no cache, still answers


async def test_pubchem_lookups_are_cached_including_not_found(monkeypatch):
    from app.clients import pubchem

    seen = []

    async def fake_lookup(name, client):
        seen.append(name)
        if name == "nosuchdrug":
            raise NotFound("PubChem has no compound named 'nosuchdrug'")
        return pubchem.Compound(2244, "CC(=O)Oc1ccccc1C(=O)O", name, "C9H8O4", "2-acetyloxybenzoic acid")

    monkeypatch.setattr(pubchem, "_lookup_name", fake_lookup)
    a = await pubchem.lookup_name("Aspirin")
    b = await pubchem.lookup_name("aspirin ")  # same compound, different case/spacing: one upstream call
    assert a == b and a.cid == 2244 and seen == ["Aspirin"]
    for _ in range(2):
        with pytest.raises(NotFound):
            await pubchem.lookup_name("nosuchdrug")
    assert seen == ["Aspirin", "nosuchdrug"]  # the miss is remembered too


async def test_pubchem_miss_gets_the_short_ttl(monkeypatch):
    from app.clients import pubchem

    ttls = {}
    real_set = MemoryCache.set

    async def spy(self, key, value, ttl):
        ttls[key] = ttl
        await real_set(self, key, value, ttl)

    monkeypatch.setattr(MemoryCache, "set", spy)

    async def fake_lookup(name, client):
        raise NotFound("none")

    monkeypatch.setattr(pubchem, "_lookup_name", fake_lookup)
    with pytest.raises(NotFound):
        await pubchem.lookup_name("zzz")
    assert list(ttls.values()) == [3600]


async def test_web_search_is_cached_per_query(monkeypatch):
    from app.clients import search

    calls = []

    async def fake(q, k, client):
        calls.append(q)
        return [search.WebResult("t", "https://x", "s")]

    monkeypatch.setattr(search, "_search", fake)
    r1 = await search.search("BACE-1 inhibitors review", 5)
    r2 = await search.search("bace-1 inhibitors REVIEW", 5)
    assert r1 == r2 == [search.WebResult("t", "https://x", "s")] and len(calls) == 1
    with pytest.raises(Exception):  # a structure-bearing query is still refused before the cache
        await search.search("CC(=O)Oc1ccccc1C(=O)OCCNC(=O)c1ccccc1", 5)


async def test_predictions_are_cached_per_model_version(monkeypatch, db_engine):
    pytest.importorskip("rdkit")
    from app.core.db import session_scope
    from app.ml.inference import MoleculePrediction, TaskPrediction
    from app.services import predictions as P

    calls = []

    def fake_predict(self, smiles, which="quantum"):
        calls.append((smiles, which))
        return MoleculePrediction(smiles, "KEY", True, 0.9, "v1", {"qed": TaskPrediction("qed", 0.5, 0.9, "high", "regression")})

    version = ["v1"]
    monkeypatch.setattr(P.PredictionService, "_predict", fake_predict)
    monkeypatch.setattr(P, "production_version", lambda name: version[0])
    async with session_scope() as db:
        svc = P.PredictionService(db)
        a = await svc._predict_cached("CCO")
        b = await svc._predict_cached("CCO")
        assert a == b and a.tasks["qed"].value == 0.5 and len(calls) == 1
        version[0] = "v2"  # a newly promoted model: its first prediction is a miss
        await svc._predict_cached("CCO")
        assert len(calls) == 2
    monkeypatch.setattr(P, "production_version", lambda name: None)
    async with session_scope() as db:
        await P.PredictionService(db)._predict_cached("CCO")
    assert len(calls) == 3  # no promoted model: nothing to key on, never cached


def test_the_cache_follows_settings(monkeypatch):
    set_cache(None)
    s = cache_mod.get_settings().model_copy(update={"cache_url": "", "redis_url": "redis://cache:6379/0"})
    monkeypatch.setattr(cache_mod, "get_settings", lambda: s)
    assert isinstance(cache_mod.get_cache(), RedisCache) and cache_mod.get_cache().url == "redis://cache:6379/0"
    set_cache(None)
    s2 = s.model_copy(update={"redis_url": ""})
    monkeypatch.setattr(cache_mod, "get_settings", lambda: s2)
    assert isinstance(cache_mod.get_cache(), MemoryCache)

