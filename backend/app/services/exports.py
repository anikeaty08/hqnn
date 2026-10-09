"""One export service every result type calls into (research-workspace.md "Worth generalising"):
CSV, SDF, JSON. CSV cells that start with = + - @ are escaped (formula injection)."""

from __future__ import annotations

import json
import uuid
from typing import Any

from rdkit import Chem
from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.csvsafe import write_csv
from app.clients.storage import Storage, get_storage, key_from_uri
from app.core.deps import require_project
from app.core.errors import Invalid, NotFound
from app.models.core import Molecule, ProjectMolecule
from app.models.jobs import DockingRun, GenerationCandidate, GenerationRun, Job, Render, TrainingRun
from app.models.ml import PredictionRun, PredictionValue
from app.models.support import Report

MOLECULE_FORMATS = ("csv", "sdf", "json")


class ExportService:
    def __init__(self, db: AsyncSession, storage: Storage | None = None):
        self.db, self.storage = db, storage or get_storage()

    async def project_molecules(self, user_id: uuid.UUID, project_id: uuid.UUID, fmt: str, stage: str | None = None) -> tuple[str, str, str]:
        """→ (content, media_type, filename). Latest stored prediction values are included per molecule."""
        if fmt not in MOLECULE_FORMATS:
            raise Invalid(f"format must be one of {MOLECULE_FORMATS}")
        await require_project(self.db, user_id, project_id, "viewer")
        q = select(ProjectMolecule, Molecule).join(Molecule, Molecule.id == ProjectMolecule.molecule_id).where(ProjectMolecule.project_id == project_id, ProjectMolecule.deleted_at.is_(None))
        if stage:
            q = q.where(ProjectMolecule.stage == stage)
        rows = (await self.db.execute(q.order_by(Molecule.canonical_smiles))).all()
        data = []
        for pm, m in rows:
            run = (await self.db.execute(
                select(PredictionRun)
                .where(
                    PredictionRun.molecule_id == m.id,
                    or_(PredictionRun.project_id == project_id,
                        (PredictionRun.project_id.is_(None) & (PredictionRun.requested_by == user_id))),
                )
                .order_by(PredictionRun.created_at.desc())
                .limit(1)
            )).scalar_one_or_none()
            vals = {v.property_key: v.value for v in (await self.db.execute(select(PredictionValue).where(PredictionValue.run_id == run.id))).scalars()} if run else {}
            data.append({"smiles": m.canonical_smiles, "inchikey": m.inchikey, "name": m.name or "", "label": pm.label or "", "notes": pm.notes or "", "stage": pm.stage, "values": vals})
        base = f"project-{project_id}"
        if fmt == "json":
            return json.dumps(data, indent=2, default=str), "application/json", f"{base}.json"
        if fmt == "sdf":
            blocks = []
            for d in data:
                mol = Chem.MolFromSmiles(d["smiles"])
                if mol is None:
                    continue
                mol.SetProp("_Name", d["name"] or d["inchikey"])
                for k in ("inchikey", "label", "stage"):
                    mol.SetProp(k, str(d[k]))
                for k, v in d["values"].items():
                    if v is not None:
                        mol.SetProp(k, f"{v:.6g}")
                blocks.append(Chem.MolToMolBlock(mol) + "".join(f">  <{p}>\n{mol.GetProp(p)}\n\n" for p in mol.GetPropNames()) + "$$$$\n")
            return "".join(blocks), "chemical/x-mdl-sdfile", f"{base}.sdf"
        keys = sorted({k for d in data for k in d["values"]})
        header = ["smiles", "inchikey", "name", "label", "notes", "stage", *keys]
        out = ([d["smiles"], d["inchikey"], d["name"], d["label"], d["notes"], d["stage"], *[d["values"].get(k, "") for k in keys]] for d in data)
        return write_csv(header, out), "text/csv", f"{base}.csv"

    async def result(self, user_id: uuid.UUID, kind: str, resource_id: uuid.UUID, fmt: str) -> tuple[str | bytes, str, str]:
        """Export a persisted result through one permission-checked path.

        `kind` is one of screening, generation, docking, training, report, or render. A missing
        artifact is a 404; unsupported format/type combinations are a 422, never a signed URL
        without checking project membership first.
        """
        if kind == "generation":
            return await self._generation(user_id, resource_id, fmt)
        if kind == "screening":
            return await self._screening(user_id, resource_id, fmt)
        if kind == "docking":
            return await self._docking(user_id, resource_id, fmt)
        if kind == "training":
            return await self._training(user_id, resource_id, fmt)
        if kind == "report":
            return await self._report(user_id, resource_id, fmt)
        if kind == "render":
            return await self._render(user_id, resource_id, fmt)
        raise Invalid("kind must be screening, generation, docking, training, report, or render")

    async def _generation(self, user_id: uuid.UUID, run_id: uuid.UUID, fmt: str) -> tuple[str, str, str]:
        run = (await self.db.execute(select(GenerationRun).where(GenerationRun.id == run_id))).scalar_one_or_none()
        if run is None:
            raise NotFound("generation run not found")
        await require_project(self.db, user_id, run.project_id, "viewer")
        rows = (await self.db.execute(
            select(GenerationCandidate, Molecule)
            .join(Molecule, Molecule.id == GenerationCandidate.molecule_id)
            .where(GenerationCandidate.run_id == run.id)
            .order_by(GenerationCandidate.score.desc())
        )).all()
        data = [{"molecule_id": str(m.id), "smiles": m.canonical_smiles, "inchikey": m.inchikey, "round": c.round_number,
                 "score": c.score, "passed_hard": c.passed_hard, "novelty": c.novelty, "already_known": c.already_known,
                 "confidence": c.confidence, "in_domain": c.in_domain, "breakdown": c.breakdown} for c, m in rows]
        return self._molecule_result(data, fmt, f"generation-{run.id}")

    async def _screening(self, user_id: uuid.UUID, job_id: uuid.UUID, fmt: str) -> tuple[str, str, str]:
        job = (await self.db.execute(select(Job).where(Job.id == job_id, Job.kind == "batch_screen"))).scalar_one_or_none()
        if job is None or job.project_id is None:
            raise NotFound("screening job not found")
        await require_project(self.db, user_id, job.project_id, "viewer")
        runs = (await self.db.execute(
            select(PredictionRun, Molecule)
            .join(Molecule, Molecule.id == PredictionRun.molecule_id)
            .where(PredictionRun.job_id == job.id)
            .order_by(PredictionRun.created_at)
        )).all()
        data = []
        for run, molecule in runs:
            values = (await self.db.execute(select(PredictionValue).where(PredictionValue.run_id == run.id))).scalars().all()
            data.append({"molecule_id": str(molecule.id), "smiles": molecule.canonical_smiles, "inchikey": molecule.inchikey,
                         "in_domain": run.in_domain, "values": {v.property_key: v.value for v in values}})
        return self._molecule_result(data, fmt, f"screening-{job.id}")

    async def _docking(self, user_id: uuid.UUID, run_id: uuid.UUID, fmt: str) -> tuple[str | bytes, str, str]:
        row = (await self.db.execute(
            select(DockingRun, Job, Molecule)
            .join(Job, Job.id == DockingRun.job_id)
            .join(Molecule, Molecule.id == DockingRun.molecule_id)
            .where(DockingRun.id == run_id)
        )).one_or_none()
        if row is None:
            raise NotFound("docking run not found")
        docking, job, molecule = row
        if job.project_id is None:
            raise NotFound("docking run not found")
        await require_project(self.db, user_id, job.project_id, "viewer")
        if fmt == "pdb":
            if not docking.pose_uri:
                raise NotFound("docking pose is not available")
            return await self._stored(key_from_uri(docking.pose_uri), "chemical/x-pdb", f"docking-{docking.id}.pdb")
        if fmt == "sdf":
            key = f"docking/{job.id}/{molecule.id}.sdf"
            return await self._stored(key, "chemical/x-mdl-sdfile", f"docking-{docking.id}.sdf")
        data = [{"run_id": str(docking.id), "job_id": str(job.id), "molecule_id": str(molecule.id), "smiles": molecule.canonical_smiles,
                 "pdb_id": docking.pdb_id, "best_score": docking.best_score, "box": docking.box, "contacts": docking.contacts}]
        if fmt == "json":
            return json.dumps(data, indent=2), "application/json", f"docking-{docking.id}.json"
        if fmt == "csv":
            return write_csv(["run_id", "molecule_id", "smiles", "pdb_id", "best_score"],
                             ([d["run_id"], d["molecule_id"], d["smiles"], d["pdb_id"], d["best_score"]] for d in data)), "text/csv", f"docking-{docking.id}.csv"
        raise Invalid("docking exports support csv, json, pdb, or sdf")

    async def _training(self, user_id: uuid.UUID, run_id: uuid.UUID, fmt: str) -> tuple[str, str, str]:
        row = (await self.db.execute(
            select(TrainingRun, Job).join(Job, Job.id == TrainingRun.job_id).where(TrainingRun.id == run_id)
        )).one_or_none()
        if row is None:
            raise NotFound("training run not found")
        run, job = row
        await require_project(self.db, user_id, run.project_id, "viewer")
        data = {"run_id": str(run.id), "job_id": str(run.job_id), "target_id": str(run.target_id) if run.target_id else None,
                "status": job.status, "property": run.property_key, "backend": run.backend, "config": run.settings, "metrics": run.metrics}
        if fmt == "json":
            return json.dumps(data, indent=2, default=str), "application/json", f"training-{run.id}.json"
        if fmt == "csv":
            return write_csv(["run_id", "status", "property", "backend", "config", "metrics"],
                             [[data[k] if isinstance(data[k], str) else json.dumps(data[k], default=str) for k in ("run_id", "status", "property", "backend", "config", "metrics")]]), "text/csv", f"training-{run.id}.csv"
        raise Invalid("training exports support csv or json")

    async def _report(self, user_id: uuid.UUID, report_id: uuid.UUID, fmt: str) -> tuple[str | bytes, str, str]:
        report = (await self.db.execute(select(Report).where(Report.id == report_id, Report.deleted_at.is_(None)))).scalar_one_or_none()
        if report is None or (report.project_id is None and report.created_by != user_id):
            raise NotFound("report not found")
        if report.project_id is not None:
            await require_project(self.db, user_id, report.project_id, "viewer")
        if fmt == "pdf":
            if not report.pdf_s3_uri:
                raise NotFound("report PDF is not available")
            return await self._stored(key_from_uri(report.pdf_s3_uri), "application/pdf", f"report-{report.id}.pdf")
        if fmt == "json":
            return json.dumps(report.content, indent=2, default=str), "application/json", f"report-{report.id}.json"
        raise Invalid("report exports support pdf or json")

    async def _render(self, user_id: uuid.UUID, render_id: uuid.UUID, fmt: str) -> tuple[bytes, str, str]:
        render = (await self.db.execute(select(Render).where(Render.id == render_id))).scalar_one_or_none()
        if render is None or render.project_id is None:
            raise NotFound("render not found")
        await require_project(self.db, user_id, render.project_id, "viewer")
        if fmt == "png":
            uri, content_type, suffix = render.still_uri, "image/png", "png"
        elif fmt == "mp4":
            uri, content_type, suffix = render.video_uri, "video/mp4", "mp4"
        else:
            raise Invalid("render exports support png or mp4")
        if not uri:
            raise NotFound(f"render {suffix} is not available")
        return await self._stored(key_from_uri(uri), content_type, f"render-{render.id}.{suffix}")

    async def _stored(self, key: str, content_type: str, filename: str) -> tuple[bytes, str, str]:
        if not await self.storage.exists(key):
            raise NotFound(f"export artifact {filename} is not available")
        return await self.storage.get(key), content_type, filename

    @staticmethod
    def _molecule_result(data: list[dict[str, Any]], fmt: str, base: str) -> tuple[str, str, str]:
        if fmt == "json":
            return json.dumps(data, indent=2, default=str), "application/json", f"{base}.json"
        if fmt == "csv":
            keys = sorted({key for item in data for key in (item.get("values") or {})})
            fields = [key for key in ("molecule_id", "smiles", "inchikey", "round", "score", "passed_hard", "novelty", "already_known", "confidence", "in_domain") if any(key in item for item in data)]
            return write_csv([*fields, *keys], ([item.get(key, "") for key in fields] + [(item.get("values") or {}).get(key, "") for key in keys] for item in data)), "text/csv", f"{base}.csv"
        if fmt == "sdf":
            blocks = []
            for item in data:
                mol = Chem.MolFromSmiles(item["smiles"])
                if mol is None:
                    continue
                mol.SetProp("_Name", item.get("inchikey", item.get("molecule_id", "molecule")))
                for key, value in item.items():
                    if key in ("smiles", "values", "breakdown") or value is None:
                        continue
                    mol.SetProp(key, json.dumps(value, default=str) if isinstance(value, (dict, list)) else str(value))
                for key, value in (item.get("values") or {}).items():
                    if value is not None:
                        mol.SetProp(key, str(value))
                blocks.append(Chem.MolToMolBlock(mol) + "$$$$\n")
            return "".join(blocks), "chemical/x-mdl-sdfile", f"{base}.sdf"
        raise Invalid("molecule result exports support csv, json, or sdf")
