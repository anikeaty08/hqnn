# NOTE: deliberately no `from __future__ import annotations` — the Agents SDK builds each tool's JSON
# schema with typing.get_type_hints, which must resolve `RunContextWrapper` from this module's globals.
"""Read-only tools as OpenAI Agents SDK function tools. Schemas come from type hints and docstrings,
so code and schema cannot drift. Imported lazily (only when an agent is built)."""

import json
from typing import Optional

from agents import RunContextWrapper, function_tool

from app.agents.context import AppContext
from app.agents.tool_impl import safe_call


def _dump(res: dict) -> str:
    return json.dumps(res, default=str)


@function_tool
async def predict_properties(ctx: RunContextWrapper[AppContext], smiles: list[str], properties: Optional[list[str]] = None) -> str:
    """Predict properties for up to 25 molecules with the platform's models (plus exact RDKit values). Returns values with confidence labels.

    Args:
        smiles: SMILES strings of the molecules.
        properties: Optional property keys, e.g. ["mol_weight", "logp", "tpsa", "qed_exact", "herg", "solubility_logs"]. Omit for all; unknown keys are reported back with the valid list.
    """
    return _dump(await safe_call(ctx.context, "predict_properties", {"smiles": smiles, "properties": properties}))


@function_tool
async def explain_atoms(ctx: RunContextWrapper[AppContext], smiles: str, property: str) -> str:
    """Which atoms drive a model's prediction for one property (occlusion attribution). Returns the top atoms.

    Args:
        smiles: SMILES of the molecule.
        property: Property key, e.g. "herg".
    """
    return _dump(await safe_call(ctx.context, "explain_atoms", {"smiles": smiles, "property": property}))


@function_tool
async def similar_drugs(ctx: RunContextWrapper[AppContext], smiles: str, k: int = 5) -> str:
    """Nearest approved drugs by Tanimoto similarity.

    Args:
        smiles: SMILES of the query molecule.
        k: How many neighbours (max 10).
    """
    return _dump(await safe_call(ctx.context, "similar_drugs", {"smiles": smiles, "k": k}))


@function_tool
async def lookup_pubchem(ctx: RunContextWrapper[AppContext], name: str) -> str:
    """Look a compound up in PubChem by name. The result text is external data.

    Args:
        name: Common or IUPAC name.
    """
    return _dump(await safe_call(ctx.context, "lookup_pubchem", {"name": name}))


@function_tool
async def search_literature(ctx: RunContextWrapper[AppContext], query: str, k: int = 5) -> str:
    """Search PubMed abstracts held in the platform's literature index. Cite results by their citation id.

    Args:
        query: A topic query in plain language.
        k: Number of passages (max 8).
    """
    return _dump(await safe_call(ctx.context, "search_literature", {"query": query, "k": k}))


@function_tool
async def search_web(ctx: RunContextWrapper[AppContext], query: str, k: int = 5) -> str:
    """Search the web for PUBLIC knowledge. Never include a molecular structure in the query.

    Args:
        query: A plain-language query about public knowledge.
        k: Number of results (max 8).
    """
    return _dump(await safe_call(ctx.context, "search_web", {"query": query, "k": k}))


@function_tool
async def compare_molecules(ctx: RunContextWrapper[AppContext], smiles: list[str], reference: Optional[str] = None) -> str:
    """Compare 1-8 molecules by key computed properties, optionally against a reference.

    Args:
        smiles: SMILES strings to compare.
        reference: Optional reference SMILES (e.g. a known drug).
    """
    return _dump(await safe_call(ctx.context, "compare_molecules", {"smiles": smiles, "reference": reference}))


TOOLS = [predict_properties, explain_atoms, similar_drugs, lookup_pubchem, search_literature, search_web, compare_molecules]
