"""Playbooks: known-good recipes the planner composes and parameterises
(ai-agents.md "Playbooks, not free invention"). Open-ended planners loop and overspend; a planner
that chooses from recipes is reliable and still feels autonomous. Also exposed for manual launch
(research-workspace.md "Workflow templates")."""

from __future__ import annotations

from dataclasses import dataclass, field

from app.agents.catalog import TOOLS, needs_approval


class PlanError(ValueError):
    pass


@dataclass(slots=True)
class PlanStep:
    tool: str
    args: dict
    summary: str
    est_cents: int = 0
    est_seconds: int = 0
    needs_approval: bool = False

    def finalise(self) -> PlanStep:
        spec = TOOLS[self.tool]
        self.est_cents = spec.est_cents(self.args)
        self.est_seconds = spec.est_seconds(self.args)
        self.needs_approval = needs_approval(self.tool, self.args)
        return self


@dataclass(slots=True)
class DiscoveryPlan:
    playbook: str
    goal: str
    steps: list[PlanStep]
    rationale: str = ""
    warnings: list[str] = field(default_factory=list)

    @property
    def est_cents(self) -> int:
        return sum(s.est_cents for s in self.steps)

    @property
    def est_seconds(self) -> int:
        return sum(s.est_seconds for s in self.steps)

    def as_dict(self) -> dict:
        return {"playbook": self.playbook, "goal": self.goal, "rationale": self.rationale, "warnings": self.warnings, "est_cents": self.est_cents,
                "est_seconds": self.est_seconds, "steps": [{"n": i + 1, "tool": s.tool, "args": s.args, "summary": s.summary, "est_cents": s.est_cents,
                                                              "est_seconds": s.est_seconds, "needs_approval": s.needs_approval} for i, s in enumerate(self.steps)]}  # fmt: skip


def _need(params: dict, *keys: str) -> None:
    missing = [k for k in keys if params.get(k) in (None, "", [])]
    if missing:
        raise PlanError(f"this playbook needs: {', '.join(missing)}")


def screen(goal: str, p: dict) -> list[PlanStep]:
    """Screen a set of molecules against a constraint set and shortlist the passes."""
    _need(p, "constraint_set_id")
    n = int(p.get("n_molecules", 0))
    steps = []
    if p.get("upload_id"):
        steps.append(PlanStep("start_screening", {"upload_id": p["upload_id"], "constraint_set_id": p["constraint_set_id"], "n_molecules": n}, f"Screen {n} molecules against your constraints"))
    elif p.get("smiles"):
        steps.append(PlanStep("predict_properties", {"smiles": p["smiles"]}, f"Predict properties for {len(p['smiles'])} molecules"))
    else:
        raise PlanError("screening needs an upload or a list of molecules")
    steps += [PlanStep("filter_results", {"constraint_set_id": p["constraint_set_id"]}, "Rank by hard-pass, then soft score"),
              PlanStep("save_to_project", {"top_k": int(p.get("top_k", 20)), "stage": "shortlisted"}, "Shortlist the top candidates")]  # fmt: skip
    return steps


def optimise(goal: str, p: dict) -> list[PlanStep]:
    """Generate seed analogues or scaffold-constrained analogues and shortlist them."""
    _need(p, "constraint_set_id")
    if p.get("scaffold_smiles"):
        gen = {k: p[k] for k in ("scaffold_smiles", "constraint_set_id", "target_id") if p.get(k)}
        gen["mode"] = "scaffold"
        summary = "Generate analogues while preserving the requested scaffold"
    else:
        if not (p.get("seed_smiles") or p.get("seed_molecule_id")):
            raise PlanError("optimising needs a seed molecule or scaffold_smiles")
        gen = {k: p[k] for k in ("seed_smiles", "seed_molecule_id", "constraint_set_id", "target_id") if p.get(k)}
        gen["mode"] = "seed"
        summary = "Generate analogues of the seed under your constraints"
    gen.update({"count": int(p.get("count", 100)), "rounds": int(p.get("rounds", 5))})
    steps = [PlanStep("start_generation", gen, summary),
             PlanStep("filter_results", {"constraint_set_id": p["constraint_set_id"], "source": "generation"}, "Keep candidates that pass every hard rule"),
             PlanStep("save_to_project", {"top_k": int(p.get("top_k", 10)), "stage": "shortlisted"}, "Shortlist the best candidates")]  # fmt: skip
    if p.get("pdb_id") or p.get("target_id"):
        steps.append(PlanStep("run_docking", {"pdb_id": p.get("pdb_id"), "target_id": p.get("target_id"), "top_k": int(p.get("dock_top_k", 5)), "n_ligands": int(p.get("dock_top_k", 5))}, "Dock the top candidates"))
    return steps


def dock(goal: str, p: dict) -> list[PlanStep]:
    """Dock the project's shortlisted molecules into a target."""
    if not (p.get("pdb_id") or p.get("target_id")):
        raise PlanError("docking needs a PDB id or a target")
    k = int(p.get("dock_top_k", 5))
    return [PlanStep("run_docking", {"pdb_id": p.get("pdb_id"), "target_id": p.get("target_id"), "stage": "shortlisted", "top_k": k, "n_ligands": k}, f"Dock up to {k} shortlisted molecules")]


def explain(goal: str, p: dict) -> list[PlanStep]:
    """Explain a set of molecules: compare, attribute, and ground in the literature."""
    smiles = p.get("smiles") or []
    if not smiles:
        raise PlanError("explaining needs at least one molecule")
    steps = [PlanStep("predict_properties", {"smiles": smiles}, "Predict properties"), PlanStep("compare_molecules", {"smiles": smiles}, "Compare side by side")]
    if p.get("property"):
        steps.append(PlanStep("explain_atoms", {"smiles": smiles[0], "property": p["property"]}, f"Which atoms drive {p['property']}?"))
    steps.append(PlanStep("search_literature", {"query": p.get("query") or goal}, "Look for supporting literature"))
    return steps


def report(goal: str, p: dict) -> list[PlanStep]:
    return [PlanStep("make_report", {"title": p.get("title") or goal[:80]}, "Write the research report")]


PLAYBOOKS = {"screen": screen, "optimise": optimise, "dock": dock, "explain": explain, "report": report}
DESCRIPTIONS = {n: (f.__doc__ or "").strip() for n, f in PLAYBOOKS.items()}
MAX_PLAN_STEPS = 12


def compose(goal: str, playbook: str, params: dict, max_steps: int = MAX_PLAN_STEPS) -> DiscoveryPlan:
    """Build a plan from a playbook. Always ends with the report step."""
    if playbook not in PLAYBOOKS:
        raise PlanError(f"unknown playbook {playbook!r}; choose from {sorted(PLAYBOOKS)}")
    steps = PLAYBOOKS[playbook](goal, params)
    if playbook != "report":
        steps.append(PlanStep("make_report", {"title": goal[:80]}, "Write the research report"))
    warnings = []
    if len(steps) > max_steps:
        steps, warnings = steps[:max_steps], [f"plan truncated to {max_steps} steps"]
    for s in steps:
        if s.tool not in TOOLS or not TOOLS[s.tool].discovery:
            raise PlanError(f"{s.tool!r} is not available to Discovery")
        s.finalise()
    return DiscoveryPlan(playbook, goal, steps, warnings=warnings)


def heuristic_playbook(goal: str, params: dict) -> str:
    """Fallback when no planner model is reachable: choose by keywords and what parameters exist."""
    g = goal.lower()
    if any(w in g for w in ("optimi", "improve", "analogue", "analog", "generate", "design")) and (params.get("seed_smiles") or params.get("seed_molecule_id")):
        return "optimise"
    if any(w in g for w in ("dock", "binding pose", "bind to")) and (params.get("pdb_id") or params.get("target_id")):
        return "dock"
    if any(w in g for w in ("explain", "why", "compare")) and params.get("smiles"):
        return "explain"
    if any(w in g for w in ("screen", "filter", "rank", "shortlist")) or params.get("upload_id"):
        return "screen"
    return "report"
