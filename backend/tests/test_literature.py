"""Filling the literature index: seed/add from PubMed, and growth from the agent's live searches."""

import asyncio
import types

from app.core.db import session_scope
from app.services.literature import LiteratureService

XML = """<PubmedArticleSet>
<PubmedArticle><MedlineCitation><PMID>35059126</PMID><Article><Journal><Title>ACS Med Chem Lett</Title></Journal>
<ArticleTitle>A Brain-Penetrant BACE1 Inhibitor</ArticleTitle><Abstract><AbstractText>The pyrazolopiperazine inhibitor lowered amyloid beta in vivo.</AbstractText></Abstract>
</Article></MedlineCitation><PubmedData><ArticleIdList><ArticleId IdType="doi">10.1021/x</ArticleId></ArticleIdList></PubmedData></PubmedArticle>
</PubmedArticleSet>"""


def fake_eutils(monkeypatch, calls):
    async def request(method, url, params=None, **kw):
        calls.append((url.rsplit("/", 1)[-1], params))
        if url.endswith("esearch.fcgi"):
            return types.SimpleNamespace(json=lambda: {"esearchresult": {"idlist": ["35059126"]}}, raise_for_status=lambda: None)
        return types.SimpleNamespace(text=XML, raise_for_status=lambda: None)

    monkeypatch.setattr("app.services.literature.request", request)


async def test_add_by_query_and_by_pmid_is_idempotent(db_engine, monkeypatch):
    calls = []
    fake_eutils(monkeypatch, calls)
    from app.literature import add

    assert await add("BACE1 inhibitors", 10) == (1, 1)
    assert await add("BACE1 inhibitors", 10) == (1, 0)  # already in the index
    async with session_scope() as db:
        svc = LiteratureService(db)
        assert await svc.count() == 1
        papers = await svc.fetch_pmids(["35059126", "not-a-pmid"])
        assert [p.pmid for p in papers] == ["35059126"] and calls[-1][1]["id"] == "35059126"
        hit = (await svc.search("BACE1 amyloid inhibitor", k=1))[0]
    assert hit["citation"] == "PMID:35059126" and "amyloid" in hit["text"]


async def test_a_live_pubmed_search_grows_the_index_in_the_background(db_engine, users, monkeypatch):
    from app.agents.context import AppContext
    from app.agents.toolkit import databases

    from app.config import get_settings

    on = get_settings().model_copy(update={"literature_autogrow": True})
    monkeypatch.setattr("app.config.get_settings", lambda: on)
    calls = []
    fake_eutils(monkeypatch, calls)

    async def summaries(method, url, **kw):
        if "esearch" in url:
            return types.SimpleNamespace(status_code=200, json=lambda: {"esearchresult": {"count": "1", "idlist": ["35059126"]}})
        return types.SimpleNamespace(status_code=200, json=lambda: {"result": {"35059126": {"title": "A Brain-Penetrant BACE1 Inhibitor", "pubdate": "2022"}}})

    monkeypatch.setattr(databases, "request", summaries)
    res = await databases.pubmed_search(AppContext(users["alice"]), query="BACE1 brain penetrant")
    assert res["papers"][0]["pmid"] == "35059126"
    for _ in range(50):  # the ingestion runs as a background task
        await asyncio.sleep(0.05)
        async with session_scope() as db:
            if await LiteratureService(db).count():
                break
    async with session_scope() as db:
        assert await LiteratureService(db).count() == 1
    assert ("efetch.fcgi", {"db": "pubmed", "id": "35059126", "retmode": "xml"}) in calls


async def test_autogrow_off_means_no_background_fetch(db_engine, users, monkeypatch):
    from app.agents.toolkit import databases

    calls = []
    fake_eutils(monkeypatch, calls)
    databases.grow_index(["35059126"])  # LITERATURE_AUTOGROW=false in tests
    await asyncio.sleep(0.1)
    assert calls == []
