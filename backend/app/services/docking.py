"""Docking & 3D: start a docking run, read results, request a Blender render (README section 1)."""

from __future__ import annotations

import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.clients.rcsb import valid_pdb_id
from app.clients.storage import Storage, get_storage
from app.core.deps import require_project
from app.core.errors import Invalid, NotFound
from app.models.core import Target, TargetStructure
from app.models.jobs import DockingRun, Job, Render
from app.services import audit
from app.services.jobs import JobService, estimate_cents
from app.services.molecules import MoleculeService


class DockingService:
    def __init__(self, db: AsyncSession, storage: Storage | None = None):
        self.db = db
        self.storage = storage or get_storage()

    async def start(self, user_id: uuid.UUID, project_id: uuid.UUID, molecule_id: uuid.UUID, pdb_id: str | None = None, target_id: uuid.UUID | None = None,
                    box: dict | None = None, exhaustiveness: int = 8) -> tuple[DockingRun, Job]:  # fmt: skip
        """Either a bare PDB id (a quick one-off) or a first-class target (`target_id`), whose first
        structure is used. Docking checkpoints per ligand; it runs on the heavy queue."""
        await require_project(self.db, user_id, project_id, "editor")
        await MoleculeService(self.db).get(molecule_id)
        if not 1 <= exhaustiveness <= 32:
            raise Invalid("exhaustiveness must be between 1 and 32")
        if target_id:
            t = (await self.db.execute(select(Target).where(Target.id == target_id, Target.project_id == project_id))).scalar_one_or_none()
            if t is None:
                raise NotFound("target not found")
            st = (await self.db.execute(select(TargetStructure).where(TargetStructure.target_id == t.id).limit(1))).scalar_one_or_none()
            if st is None:
                raise Invalid("this target has no structure yet")
            pdb_id = st.pdb_id
        if not pdb_id:
            raise Invalid("give a PDB id or a target")
        pdb_id = valid_pdb_id(pdb_id)
        if box is not None:
            from app.docking.prep import find_box

            try:
                find_box("", box)
            except ValueError as exc:
                raise Invalid(str(exc)) from exc
        job = await JobService(self.db).create(user_id, "docking", {"molecule_ids": [str(molecule_id)], "pdb_id": pdb_id, "box": box,
                                                                      "exhaustiveness": exhaustiveness, "n_ligands": 1}, project_id=project_id)  # fmt: skip
        run = DockingRun(job_id=job.id, molecule_id=molecule_id, target_id=target_id, pdb_id=pdb_id, box=box)
        self.db.add(run)
        await self.db.flush()
        await audit.record(self.db, user_id, "docking_run", run.id, "create", after={"pdb_id": pdb_id})
        return run, job

    async def start_many(self, user_id: uuid.UUID, project_id: uuid.UUID, molecule_ids: list[uuid.UUID], pdb_id: str | None = None, target_id: uuid.UUID | None = None,
                         box: dict | None = None, exhaustiveness: int = 8) -> Job:  # fmt: skip
        """Dock several ligands in one job (checkpointed per ligand). Used by Discovery's `run_docking`
        and the "Send to Docking" action on a shortlist."""
        if not molecule_ids or len(molecule_ids) > 50:
            raise Invalid("dock between 1 and 50 molecules at once")
        run, job = await self.start(user_id, project_id, molecule_ids[0], pdb_id, target_id, box, exhaustiveness)
        job.payload = {**job.payload, "molecule_ids": [str(m) for m in molecule_ids], "n_ligands": len(molecule_ids)}
        job.est_cents = estimate_cents("docking", job.payload)
        return job

    async def get(self, user_id: uuid.UUID, run_id: uuid.UUID) -> dict:
        run = (await self.db.execute(select(DockingRun).where(DockingRun.id == run_id))).scalar_one_or_none()
        if run is None:
            raise NotFound("docking run not found")
        job = (await self.db.execute(select(Job).where(Job.id == run.job_id))).scalar_one()
        await require_project(self.db, user_id, job.project_id, "viewer") if job.project_id else None
        return {"id": str(run.id), "status": job.status, "pdb_id": run.pdb_id, "best_score": run.best_score, "box": run.box, "contacts": run.contacts,
                "pose_url": self.storage.presign_get(run.pose_uri.split("://", 1)[1].split("/", 1)[-1] if run.pose_uri and run.pose_uri.startswith("s3://") else run.pose_uri.replace("local://", "")) if run.pose_uri else None}  # fmt: skip

    async def view(self, user_id: uuid.UUID, run_id: uuid.UUID) -> dict:
        """Everything the in-browser 3D viewer draws: the docked pose and the pocket around it, as text."""
        from app.clients.rcsb import fetch_pdb
        from app.clients.storage import key_from_uri
        from app.docking import prep

        run = (await self.db.execute(select(DockingRun).where(DockingRun.id == run_id))).scalar_one_or_none()
        if run is None or not run.pose_uri:
            raise NotFound("this docking run has no pose yet")
        job = (await self.db.execute(select(Job).where(Job.id == run.job_id))).scalar_one()
        if job.project_id:
            await require_project(self.db, user_id, job.project_id, "viewer")
        pose = (await self.storage.get(key_from_uri(run.pose_uri))).decode()
        center = (run.box or {}).get("center")
        receptor = prep.pocket_pdb(await fetch_pdb(run.pdb_id), center) if center else ""
        return {"id": str(run.id), "pdb_id": run.pdb_id, "pose_pdb": pose, "receptor_pdb": receptor, "box": run.box, "best_score": run.best_score, "contacts": run.contacts}

    async def request_render(self, user_id: uuid.UUID, project_id: uuid.UUID, molecule_id: uuid.UUID, docking_run_id: uuid.UUID | None = None,
                             turntable: bool = True, resolution: int = 720, samples: int = 32) -> tuple[Render, Job]:  # fmt: skip
        await require_project(self.db, user_id, project_id, "editor")
        await MoleculeService(self.db).get(molecule_id)
        if not 256 <= resolution <= 2160 or not 8 <= samples <= 1024:
            raise Invalid("resolution must be 256–2160 and samples 8–1024")
        if docking_run_id:
            d = (await self.db.execute(select(DockingRun).where(DockingRun.id == docking_run_id))).scalar_one_or_none()
            if d is None or d.molecule_id != molecule_id:
                raise NotFound("docking run not found for this molecule")
        settings = {"turntable": turntable, "resolution": resolution, "samples": samples, "frames": 48 if turntable else 0}
        job = await JobService(self.db).create(user_id, "render", {"molecule_id": str(molecule_id), "docking_run_id": str(docking_run_id) if docking_run_id else None, **settings}, project_id=project_id)  # fmt: skip
        r = Render(job_id=job.id, molecule_id=molecule_id, docking_run_id=docking_run_id, project_id=project_id, settings=settings)
        self.db.add(r)
        await self.db.flush()
        return r, job

    async def get_render(self, user_id: uuid.UUID, render_id: uuid.UUID) -> dict:
        r = (await self.db.execute(select(Render).where(Render.id == render_id))).scalar_one_or_none()
        if r is None or r.project_id is None:
            raise NotFound("render not found")
        await require_project(self.db, user_id, r.project_id, "viewer")
        job = (await self.db.execute(select(Job).where(Job.id == r.job_id))).scalar_one()
        key = lambda uri: uri.replace("local://", "") if uri.startswith("local://") else uri.split("/", 3)[3]  # noqa: E731
        return {"id": str(r.id), "status": job.status, "progress_pct": job.progress_pct,
                "still_url": self.storage.presign_get(key(r.still_uri)) if r.still_uri else None,
                "video_url": self.storage.presign_get(key(r.video_uri)) if r.video_uri else None}  # fmt: skip
