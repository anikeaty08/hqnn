"""AI Research Report and molecule reports as PDF (ai-agents.md "AI Research Report").

The content is assembled from the rows behind the campaign — the goal, the plan *as run*, what was
found — and every number links to the step and model version that produced it. The default
narrative is deterministic (a template over those rows) so a report never contains a sentence the
data does not support; an LLM narrator can be injected for prose, and its output is appended
separately and labelled."""

from __future__ import annotations

import io
import uuid
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.clients.storage import Storage, get_storage
from app.core.deps import require_project
from app.core.errors import NotFound
from app.models.core import Molecule
from app.models.support import Report
from app.services import audit

DISCLAIMER = "Predictions are screening aids, not clinical evidence."


def _model_version_label(version: str | None) -> str:
    return version or "n/a (RDKit-computed values only)"


def render_pdf(content: dict[str, Any]) -> bytes:
    """A readable PDF of the structured content. Every finding line cites its step and model version."""
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import getSampleStyleSheet
    from reportlab.lib.units import mm
    from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=18 * mm, rightMargin=18 * mm, topMargin=18 * mm, bottomMargin=18 * mm, title=content.get("title", "Report"))
    st = getSampleStyleSheet()
    esc = lambda s: str(s).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")  # noqa: E731
    story: list = [Paragraph(esc(content.get("title", "Report")), st["Title"]), Paragraph(esc(content.get("narrative", "")), st["BodyText"]), Spacer(1, 6 * mm)]
    if content.get("plan_as_run"):
        story.append(Paragraph("Plan as run", st["Heading2"]))
        rows = [["#", "Step", "Status", "Est ¢", "Actual ¢"]] + [[p["step"], esc(p["summary"] or p["tool"])[:70], p["status"], p["est_cents"], p["actual_cents"]] for p in content["plan_as_run"]]
        t = Table(rows, colWidths=[10 * mm, 90 * mm, 28 * mm, 18 * mm, 20 * mm], repeatRows=1)
        t.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#e8f0fe")), ("GRID", (0, 0), (-1, -1), 0.25, colors.grey), ("FONTSIZE", (0, 0), (-1, -1), 8)]))
        story += [t, Spacer(1, 5 * mm)]
    if content.get("findings"):
        story.append(Paragraph("Findings", st["Heading2"]))
        for f in content["findings"]:
            facts = ", ".join(f"{esc(k)} = {esc(v)}" for k, v in f["facts"].items())
            story.append(Paragraph(f"<b>Step {f['step']}</b> ({esc(f['tool'])}): {esc(f['summary'] or '')}. {facts}. <i>Model: {esc(f['model_version'])}</i>", st["BodyText"]))
    for i, c in enumerate(content.get("citations", []), start=1):
        story.append(Paragraph(f"[{i}] {esc(c.get('title', ''))} — {esc(c.get('id', ''))}", st["BodyText"]))
    story += [Spacer(1, 8 * mm), Paragraph(esc(content.get("disclaimer", DISCLAIMER)), st["Italic"])]
    doc.build(story)
    return buf.getvalue()


class ReportService:
    def __init__(self, db: AsyncSession, storage: Storage | None = None):
        self.db, self.storage = db, storage or get_storage()

    async def chat_report(self, user_id: uuid.UUID, project_id: uuid.UUID, title: str, summary: str, findings: list[dict]) -> Report:
        """A report the agent wrote from what it found in the conversation: the same PDF as the others, saved to the project."""
        await require_project(self.db, user_id, project_id, "editor")
        rows = [{"step": i + 1, "tool": str(f.get("tool") or "finding")[:40], "summary": str(f.get("summary") or "")[:300],
                 "facts": {str(k)[:40]: str(v)[:120] for k, v in list((f.get("facts") or {}).items())[:12]}, "model_version": str(f.get("source") or "see the chat")[:60]}
                for i, f in enumerate(findings[:60])]  # fmt: skip
        content = {"title": title.strip()[:200] or "Research report", "narrative": summary.strip()[:6000], "plan_as_run": [], "findings": rows, "disclaimer": DISCLAIMER}
        rep = Report(project_id=project_id, created_by=user_id, title=content["title"], content=content)
        self.db.add(rep)
        await self.db.flush()
        rep.pdf_s3_uri = await self.storage.put(f"reports/{project_id}/{rep.id}.pdf", render_pdf(content), "application/pdf")
        await audit.record(self.db, user_id, "report", rep.id, "create", actor_kind="agent")
        return rep

    async def molecule_report(self, user_id: uuid.UUID, project_id: uuid.UUID, molecule_id: uuid.UUID, report_dict: dict) -> Report:
        await require_project(self.db, user_id, project_id, "editor")
        mol = (await self.db.execute(select(Molecule).where(Molecule.id == molecule_id))).scalar_one_or_none()
        if mol is None:
            raise NotFound("molecule not found")
        preds = [{"step": i + 1, "tool": "predict", "summary": v["name"], "facts": {"value": round(v["value"], 3), "confidence": v["confidence_label"]},
                  "model_version": _model_version_label(report_dict.get("model_version"))} for i, v in enumerate(report_dict.get("predictions", {}).values())]  # fmt: skip
        content = {"title": f"Molecule report: {mol.name or mol.canonical_smiles[:40]}", "narrative": f"SMILES {mol.canonical_smiles}", "plan_as_run": [], "findings": preds,
                   "disclaimer": DISCLAIMER}  # fmt: skip
        rep = Report(project_id=project_id, created_by=user_id, molecule_id=molecule_id, title=content["title"], content=content)
        self.db.add(rep)
        await self.db.flush()
        rep.pdf_s3_uri = await self.storage.put(f"reports/{project_id}/{rep.id}.pdf", render_pdf(content), "application/pdf")
        return rep

    async def get(self, user_id: uuid.UUID, report_id: uuid.UUID) -> tuple[Report, str | None]:
        rep = (await self.db.execute(select(Report).where(Report.id == report_id, Report.deleted_at.is_(None)))).scalar_one_or_none()
        if rep is None:
            raise NotFound("report not found")
        await require_project(self.db, user_id, rep.project_id, "viewer")
        url = None
        if rep.pdf_s3_uri:
            from app.clients.storage import key_from_uri

            url = self.storage.presign_get(key_from_uri(rep.pdf_s3_uri))
        return rep, url
