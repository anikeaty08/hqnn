"""Fill the platform's literature index (the RAG behind search_literature) from PubMed.

    python -m app.literature seed [--per-topic 40]   curated drug-discovery topics
    python -m app.literature add "query" [--max 50]   one topic
    python -m app.literature count                    documents in the index

Idempotent: a paper already in the index (by PMID) is skipped. NCBI allows ~3 requests a second
without an API key; topics are fetched one after another with a pause between them."""

from __future__ import annotations

import argparse
import asyncio
import sys

from app.core.db import session_scope
from app.services.literature import LiteratureService

# What this platform is asked about: the five assigned properties, ADMET endpoints, common targets
# and the HQNN research question itself.
TOPICS = [
    "hERG channel inhibition drug cardiotoxicity prediction",
    "drug-induced liver injury prediction",
    "Ames mutagenicity structural alerts",
    "Tox21 toxicity prediction machine learning",
    "aqueous solubility prediction small molecules",
    "lipophilicity logD drug design",
    "blood-brain barrier permeability prediction",
    "cytochrome P450 inhibition prediction",
    "plasma protein binding drug discovery",
    "Caco-2 permeability oral absorption",
    "drug-likeness QED Lipinski rule of five",
    "PAINS pan-assay interference compounds",
    "BACE1 inhibitors Alzheimer's disease medicinal chemistry",
    "kinase inhibitor selectivity design",
    "HIV integrase inhibitors",
    "molecular docking virtual screening AutoDock Vina",
    "de novo molecular generation reinforcement learning",
    "graph neural networks molecular property prediction",
    "quantum machine learning drug discovery",
    "variational quantum circuits barren plateaus",
    "synthetic accessibility retrosynthesis planning",
    "applicability domain QSAR models",
]


async def add(query: str, retmax: int) -> tuple[int, int]:
    async with session_scope() as db:
        svc = LiteratureService(db)
        papers = await svc.fetch_pubmed(query, retmax)
        return len(papers), await svc.ingest(papers)


async def main(argv: list[str]) -> int:
    p = argparse.ArgumentParser(prog="app.literature", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("seed")
    s.add_argument("--per-topic", type=int, default=40)
    a = sub.add_parser("add")
    a.add_argument("query")
    a.add_argument("--max", type=int, default=50)
    sub.add_parser("count")
    args = p.parse_args(argv)
    if args.cmd == "count":
        async with session_scope() as db:
            print(await LiteratureService(db).count(), "documents")
        return 0
    jobs = TOPICS if args.cmd == "seed" else [args.query]
    n = args.per_topic if args.cmd == "seed" else args.max
    total = 0
    for q in jobs:
        try:
            found, new = await add(q, n)
        except Exception as exc:  # noqa: BLE001 - one failed topic does not stop the seed
            print(f"  ! {q}: {type(exc).__name__}: {exc}", flush=True)
            continue
        total += new
        print(f"  {new:3d} new / {found:3d} found  {q}", flush=True)
        await asyncio.sleep(0.5)  # stay under NCBI's request rate
    async with session_scope() as db:
        print(f"added {total}; the index now holds {await LiteratureService(db).count()} documents")
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main(sys.argv[1:])))
