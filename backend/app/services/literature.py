"""RAG over PubMed abstracts in pgvector (ai-agents.md). Ingest → chunk → embed → store; search by
cosine similarity. Every claim downstream is cited with PMID/DOI."""

from __future__ import annotations

import math
import re
import xml.etree.ElementTree as ET
from dataclasses import dataclass

from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.clients.bedrock import Embedder, cosine
from app.clients.http import request
from app.models.ai import LiteratureChunk, LiteratureDocument

EUTILS = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils"
CHUNK_CHARS, OVERLAP = 1200, 150


def chunk_text(text_: str, size: int = CHUNK_CHARS, overlap: int = OVERLAP) -> list[str]:
    """Sentence-aware chunks with overlap, never an empty chunk."""
    text_ = " ".join(text_.split())
    if len(text_) <= size:
        return [text_] if text_ else []
    sentences = re.split(r"(?<=[.!?])\s+", text_)
    chunks, cur = [], ""
    for s in sentences:
        if cur and len(cur) + len(s) + 1 > size:
            chunks.append(cur)
            cur = cur[-overlap:] + " " + s if overlap else s
        else:
            cur = f"{cur} {s}".strip()
    if cur:
        chunks.append(cur)
    return [c for c in chunks if c.strip()]


@dataclass(frozen=True, slots=True)
class Paper:
    pmid: str
    title: str
    abstract: str
    journal: str | None = None
    year: int | None = None
    doi: str | None = None


def parse_pubmed_xml(xml: str) -> list[Paper]:
    out = []
    root = ET.fromstring(xml)  # noqa: S314 - NCBI's own response, parsed without entity expansion of external DTDs
    for art in root.iter("PubmedArticle"):
        pmid = art.findtext(".//PMID")
        title = "".join(art.find(".//ArticleTitle").itertext()) if art.find(".//ArticleTitle") is not None else ""
        abstract = " ".join("".join(a.itertext()) for a in art.findall(".//AbstractText"))
        if not pmid or not abstract:
            continue
        year = art.findtext(".//PubDate/Year") or (art.findtext(".//PubDate/MedlineDate") or "")[:4]
        doi = next((i.text for i in art.findall(".//ArticleId") if i.get("IdType") == "doi"), None)
        out.append(Paper(pmid, title.strip(), abstract.strip(), art.findtext(".//Journal/Title"), int(year) if year and year.isdigit() else None, doi))
    return out


class LiteratureService:
    def __init__(self, db: AsyncSession, embedder: Embedder | None = None):
        self.db = db
        self.embedder = embedder or Embedder()

    async def fetch_pubmed(self, query: str, retmax: int = 50, client=None) -> list[Paper]:
        r = await request("GET", f"{EUTILS}/esearch.fcgi", params={"db": "pubmed", "term": query, "retmax": retmax, "retmode": "json"}, client=client)
        r.raise_for_status()
        ids = r.json()["esearchresult"]["idlist"]
        if not ids:
            return []
        r = await request("GET", f"{EUTILS}/efetch.fcgi", params={"db": "pubmed", "id": ",".join(ids), "retmode": "xml"}, client=client, timeout=60.0)
        r.raise_for_status()
        return parse_pubmed_xml(r.text)

    async def fetch_pmids(self, pmids: list[str], client=None) -> list[Paper]:
        """Full records (title, abstract, journal, year, DOI) for known PubMed ids."""
        ids = [p for p in pmids if p.isdigit()][:200]
        if not ids:
            return []
        r = await request("GET", f"{EUTILS}/efetch.fcgi", params={"db": "pubmed", "id": ",".join(ids), "retmode": "xml"}, client=client, timeout=60.0)
        r.raise_for_status()
        return parse_pubmed_xml(r.text)

    async def ingest(self, papers: list[Paper]) -> int:
        """Idempotent on PMID/DOI. Returns the number of new documents."""
        added = 0
        for p in papers:
            exists = (await self.db.execute(select(LiteratureDocument.id).where(LiteratureDocument.pmid == p.pmid))).scalar_one_or_none()
            if exists:
                continue
            doc = LiteratureDocument(pmid=p.pmid, doi=p.doi, title=p.title, journal=p.journal, year=p.year, url=f"https://pubmed.ncbi.nlm.nih.gov/{p.pmid}/")
            self.db.add(doc)
            await self.db.flush()
            chunks = chunk_text(f"{p.title}. {p.abstract}")
            for i, (c, v) in enumerate(zip(chunks, await self.embedder.embed(chunks), strict=True)):
                self.db.add(LiteratureChunk(document_id=doc.id, chunk_no=i, text=c, embedding=v))
            added += 1
        return added

    async def count(self) -> int:
        from sqlalchemy import func

        return int((await self.db.execute(select(func.count()).select_from(LiteratureDocument))).scalar_one())

    async def search(self, query: str, k: int = 5) -> list[dict]:
        """Top-k chunks by cosine similarity, one per document, each with its citation."""
        if not query.strip():
            return []
        qv = (await self.embedder.embed([query]))[0]
        if self.db.bind is not None and self.db.bind.dialect.name == "postgresql":
            rows = (await self.db.execute(text(
                "SELECT c.text, c.chunk_no, d.pmid, d.doi, d.title, d.year, d.url, 1 - (c.embedding <=> CAST(:q AS vector)) AS score "
                "FROM literature_chunks c JOIN literature_documents d ON d.id = c.document_id ORDER BY c.embedding <=> CAST(:q AS vector) LIMIT :n"),
                {"q": "[" + ",".join(f"{x:.6f}" for x in qv) + "]", "n": k * 3})).all()  # fmt: skip
            hits = [dict(zip(("text", "chunk_no", "pmid", "doi", "title", "year", "url", "score"), r, strict=True)) for r in rows]
        else:
            rows = (await self.db.execute(select(LiteratureChunk, LiteratureDocument).join(LiteratureDocument, LiteratureDocument.id == LiteratureChunk.document_id))).all()
            hits = [{"text": c.text, "chunk_no": c.chunk_no, "pmid": d.pmid, "doi": d.doi, "title": d.title, "year": d.year, "url": d.url, "score": cosine(qv, c.embedding)} for c, d in rows]
            hits.sort(key=lambda h: -h["score"])
        seen, out = set(), []
        for h in hits:
            key = h["pmid"] or h["doi"] or h["title"]
            if key in seen or (h["score"] is not None and math.isnan(h["score"])):
                continue
            seen.add(key)
            out.append({**h, "score": round(float(h["score"]), 4), "citation": f"PMID:{h['pmid']}" if h["pmid"] else f"DOI:{h['doi']}"})
            if len(out) == k:
                break
        return out
