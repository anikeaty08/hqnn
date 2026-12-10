"""The final message, written from the saved results, not from memory: every number in it is copied from a table."""

from __future__ import annotations

from app.workflow.steps import IDS, TITLES

MARK = {"done": "done", "skipped": "skipped", "failed": "failed", "pending": "not reached", "running": "stopped here"}


def write(s: dict, cancelled: bool = False) -> str:
    d, p = s["data"], s["params"]
    lines = ["**The workflow " + ("was stopped." if cancelled else "has finished.") + "**", ""]
    for i in IDS:
        st = s["steps"][i]
        lines.append(f"- {TITLES[i]}: {MARK.get(st['status'], st['status'])}" + (f" ({st['note']})" if st.get("note") else ""))
    if d.get("generated"):
        g = d["generated"]
        lines += ["", f"**Generated:** {g['made']} molecules, {g['passed']} passed the {p.get('constraints') or 'default'} constraints."]
    kept = d.get("kept") or []
    if kept:
        scores = {r["smiles"]: r for r in d.get("shortlist", [])}
        docked = {r["smiles"]: r["score"] for r in d.get("docked", [])}
        lines += ["", f"**Kept ({len(kept)}):**", "", "| Molecule | Check score | Docking score | Route |", "| --- | --- | --- | --- |"]
        for smi in kept:
            sc = scores.get(smi, {}).get("score")
            route = d.get("routes", {}).get(smi)
            lines.append(f"| `{smi}` | {'-' if sc is None else f'{sc:.2f}'} | {'-' if smi not in docked else f'{docked[smi]:.1f}'} | "
                         f"{'-' if route is None else 'found' if route.get('solved') else 'not found'} |")
        lines += ["", "More negative docking scores mean tighter predicted binding. These are model predictions, not lab results."]
    elif not cancelled:
        lines += ["", "No molecule was kept. The steps above say where it stopped."]
    problems = [f"{TITLES[i]}: {s['steps'][i]['note']}" for i in IDS if s["steps"][i]["status"] in ("skipped", "failed") and s["steps"][i].get("note")]
    if problems:
        lines += ["", "**What did not work:** " + "; ".join(problems)]
    lines += ["", "Next: look over the kept molecules on the project board, then test the best in the lab."]
    return "\n".join(lines)
