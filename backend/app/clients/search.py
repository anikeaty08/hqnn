"""Web search for the agents. Claude on Bedrock cannot use the SDK's hosted WebSearchTool (OpenAI
Responses API only), so `search_web` is our own function tool over Tavily or Brave.

Privacy (security.md "AI safety"): queries go to a third party, so a query that contains a
structure — a SMILES string a user has not published — is refused server-side, whatever the model
was told."""

from __future__ import annotations

import re
from dataclasses import asdict, dataclass

from app.clients.http import request
from app.config import get_settings
from app.core.cache import cached
from app.core.errors import Invalid, Upstream

# A SMILES-looking token: no spaces, length >= 12, drawn from SMILES characters, with at least two
# structural markers (ring digits, brackets, branches, bond symbols, aromatic lowercase).
_SMILES_TOKEN = re.compile(r"[A-Za-z0-9@+\-\[\]\(\)\\/=#$%.]{12,}")
_MARKERS = re.compile(r"[\(\)\[\]=#]|\d[A-Za-z]|[a-z]\d")


def contains_structure(query: str) -> bool:
    for tok in _SMILES_TOKEN.findall(query):
        if len(_MARKERS.findall(tok)) >= 2 and not tok.lower().startswith(("http", "www")):
            return True
    return False


@dataclass(frozen=True, slots=True)
class WebResult:
    title: str
    url: str
    snippet: str


def sanitise_query(query: str) -> str:
    q = " ".join(query.split())[:300]
    if not q:
        raise Invalid("empty search query")
    if contains_structure(q):
        raise Invalid("search queries must be about public knowledge: remove the molecular structure from the query")
    return q


async def search(query: str, k: int = 5, client=None) -> list[WebResult]:
    q = sanitise_query(query)  # refuses a structure-bearing query before anything, cache included
    if client is not None:  # an injected transport (tests) talks to it directly
        return await _search(q, k, client)
    s = get_settings()
    return await cached("web_search", (s.search_provider, q.lower(), k), s.cache_ttl_search_s, lambda: _search(q, k, None),
                        encode=lambda rs: [asdict(r) for r in rs], decode=lambda rows: [WebResult(**r) for r in rows])  # fmt: skip


async def _search(q: str, k: int, client) -> list[WebResult]:
    s = get_settings()
    if s.search_provider == "tavily":
        if not s.tavily_api_key:
            raise Upstream("web search is not configured")
        r = await request("POST", "https://api.tavily.com/search", json={"api_key": s.tavily_api_key, "query": q, "max_results": k}, client=client)
        r.raise_for_status()
        return [WebResult(x["title"], x["url"], x.get("content", "")[:500]) for x in r.json().get("results", [])][:k]
    if not s.brave_api_key:
        raise Upstream("web search is not configured")
    r = await request("GET", "https://api.search.brave.com/res/v1/web/search", params={"q": q, "count": k}, headers={"X-Subscription-Token": s.brave_api_key}, client=client)
    r.raise_for_status()
    return [WebResult(x["title"], x["url"], x.get("description", "")[:500]) for x in r.json().get("web", {}).get("results", [])][:k]
