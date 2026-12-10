"""The tool catalogue (docs/design/ai-agents.md "Tools"): which tools exist, which are read-only,
which need approval, and what they cost.

Ask AI is given *only* read tools — by construction, not by instruction. Discovery's write tools
only propose; a proposed step waits for an explicit approval recorded with who and when."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from app.services.jobs import estimate_cents

SCREEN_APPROVAL_THRESHOLD = 100  # molecules; above this a screening step needs approval
PREDICT_APPROVAL_THRESHOLD = 20  # "predicting a handful of molecules" never needs approval


@dataclass(frozen=True, slots=True)
class ToolSpec:
    name: str
    kind: str  # read | write
    ask: bool  # available to Ask AI (read-only agent)
    discovery: bool
    est_seconds: Callable[[dict], int]
    est_cents: Callable[[dict], int]
    needs_approval: Callable[[dict], bool]
    description: str = ""


def _never(_: dict) -> bool:
    return False


def _always(_: dict) -> bool:
    return True


def _free(_: dict) -> int:
    return 0


READ = dict(kind="read", ask=True, discovery=True, needs_approval=_never, est_cents=_free)
TOOLS: dict[str, ToolSpec] = {
    t.name: t
    for t in [
        ToolSpec("predict_properties", **{**READ, "needs_approval": lambda a: len(a.get("smiles", [])) > PREDICT_APPROVAL_THRESHOLD},
                 est_seconds=lambda a: 2 + len(a.get("smiles", [])), description="Predict properties with our models"),
        ToolSpec("explain_atoms", **READ, est_seconds=lambda a: 5, description="Atom-level attribution for a predicted property"),
        ToolSpec("similar_drugs", **READ, est_seconds=lambda a: 1, description="Nearest approved drugs"),
        ToolSpec("lookup_pubchem", **READ, est_seconds=lambda a: 2, description="PubChem name/CID lookup"),
        ToolSpec("search_literature", **READ, est_seconds=lambda a: 3, description="RAG over PubMed abstracts"),
        ToolSpec("search_web", **READ, est_seconds=lambda a: 4, description="Web search (public knowledge only)"),
        ToolSpec("compare_molecules", **READ, est_seconds=lambda a: 3, description="Side-by-side comparison"),
        # workspace awareness
        ToolSpec("get_project_overview", **READ, est_seconds=lambda a: 1, description="The project: molecules by stage, targets, recent jobs"),
        ToolSpec("query_results", **READ, est_seconds=lambda a: 1, description="Project molecules ranked by a property's latest value"),
        ToolSpec("list_project_molecules", **READ, est_seconds=lambda a: 1, description="The project's molecules with SMILES, paged"),
        ToolSpec("get_job_result", **READ, est_seconds=lambda a: 1, description="A job's status and stored result"),
        ToolSpec("search_project_knowledge", **READ, est_seconds=lambda a: 2, description="Relevant passages of the project's reference documents"),
        # exact chemistry
        ToolSpec("compute_descriptors", **READ, est_seconds=lambda a: 1, description="All RDKit-computed values, rules and alerts"),
        ToolSpec("check_constraints", **READ, est_seconds=lambda a: 1, description="A molecule against a constraint set or preset, rule by rule"),
        ToolSpec("standardize_molecule", **READ, est_seconds=lambda a: 1, description="Clean a structure the way the platform stores it"),
        ToolSpec("substructure_search", **READ, est_seconds=lambda a: 3, description="Molecules containing a substructure"),
        ToolSpec("similarity_search", **READ, est_seconds=lambda a: 3, description="Nearest molecules by Tanimoto similarity"),
        # public science databases
        ToolSpec("chembl_bioactivity", **READ, est_seconds=lambda a: 4, description="Measured potencies against a target (ChEMBL)"),
        ToolSpec("uniprot_target", **READ, est_seconds=lambda a: 3, description="Target biology (UniProt)"),
        ToolSpec("pdb_structures", **READ, est_seconds=lambda a: 4, description="Experimental structures (RCSB PDB)"),
        ToolSpec("pubmed_search", **READ, est_seconds=lambda a: 3, description="Live PubMed search"),
        # model insight
        ToolSpec("get_model_card", **READ, est_seconds=lambda a: 1, description="The production model and its held-out metrics"),
        ToolSpec("compare_quantum_classical", **READ, est_seconds=lambda a: 3, description="Quantum model vs its classical twin on one molecule"),
        # the agent's task list (a conversation feature: Discovery's plan is its own checklist)
        ToolSpec("update_plan", kind="read", ask=True, discovery=False, needs_approval=_never, est_cents=_free, est_seconds=lambda a: 0,
                 description="Write or update the agent's task list"),
        ToolSpec("filter_results", kind="read", ask=False, discovery=True, needs_approval=_never, est_cents=_free, est_seconds=lambda a: 1,
                 description="Filter/rank existing results by a constraint set"),
        ToolSpec("start_screening", kind="write", ask=False, discovery=True, est_seconds=lambda a: 30 + a.get("n_molecules", 0) // 10,
                 est_cents=lambda a: estimate_cents("batch_screen", a), needs_approval=lambda a: a.get("n_molecules", 0) > SCREEN_APPROVAL_THRESHOLD,
                 description="Screen molecules against a constraint set"),
        ToolSpec("start_generation", kind="write", ask=False, discovery=True, est_seconds=lambda a: 60 * a.get("rounds", 5),
                 est_cents=lambda a: estimate_cents("generation", a), needs_approval=_always, description="Generate candidate molecules"),
        ToolSpec("run_docking", kind="write", ask=False, discovery=True, est_seconds=lambda a: 90 * max(1, a.get("n_ligands", 1)),
                 est_cents=lambda a: estimate_cents("docking", a), needs_approval=_always, description="Dock molecules into a target"),
        ToolSpec("start_training", kind="write", ask=False, discovery=True, est_seconds=lambda a: 20 * a.get("epochs", 40),
                 est_cents=lambda a: estimate_cents("training", a), needs_approval=lambda a: a.get("backend") == "real_hardware",
                 description="Quantum Lab run on any backend; the gate fires only for real hardware"),
        ToolSpec("save_to_project", kind="write", ask=False, discovery=True, est_seconds=lambda a: 1, est_cents=_free, needs_approval=_always,
                 description="Save molecules to the project"),
        ToolSpec("make_report", kind="write", ask=False, discovery=True, est_seconds=lambda a: 20, est_cents=lambda a: estimate_cents("report", a),
                 needs_approval=_never, description="Write the AI Research Report"),
    ]
}
JOB_TOOLS = {"start_screening", "start_generation", "run_docking", "start_training"}  # these start a real job and park the step


def ask_tool_names() -> list[str]:
    """Ask AI never receives a write tool."""
    return [t.name for t in TOOLS.values() if t.ask and t.kind == "read"]


def needs_approval(tool: str, args: dict) -> bool:
    spec = TOOLS.get(tool)
    if spec is None:
        raise KeyError(f"unknown tool {tool!r}")
    return spec.needs_approval(args)
