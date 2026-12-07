"""Projects, members/roles, soft delete + Trash, comments, targets (research-workspace.md,
data-model.md "History, edits and deletes")."""

from __future__ import annotations

import uuid
from datetime import timedelta

from sqlalchemy import delete, func, select, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased

from app.config import get_settings
from app.core import keypolicy
from app.core.deps import ROLE_RANK, get_role, require_project
from app.core.errors import Conflict, Forbidden, Invalid, NotFound
from app.models.ai import ChatMessage, ChatSession
from app.models.base import as_utc, utcnow
from app.models.support import ApiKey
from app.models.core import Comment, Project, ProjectMember, ProjectMolecule, Target, TargetStructure, User
from app.models.support import AuditLog, Report
from app.services import audit

TRASHABLE = {"project": Project, "project_molecule": ProjectMolecule, "chat_session": ChatSession, "chat_message": ChatMessage, "report": Report}
COMMENTABLE = ("molecule", "prediction_run", "docking_run", "generation_run", "training_run", "job", "target")


class ProjectService:
    def __init__(self, db: AsyncSession):
        self.db = db

    # ---- projects & members --------------------------------------------------------------
    async def create(self, user_id: uuid.UUID, name: str, description: str | None = None) -> Project:
        """Creates exactly one member row — the creator, as owner. Sharing is inviting a second."""
        name = name.strip()
        if not name:
            raise Invalid("a project needs a name")
        p = Project(name=name, description=description, created_by=user_id)
        self.db.add(p)
        await self.db.flush()
        self.db.add(ProjectMember(project_id=p.id, user_id=user_id, role="owner", invited_by=user_id, invited_at=utcnow(), accepted_at=utcnow()))
        await audit.record(self.db, user_id, "project", p.id, "create", after={"name": name})
        return p

    async def list(self, user_id: uuid.UUID) -> list[tuple[Project, str]]:
        rows = (await self.db.execute(
            select(Project, ProjectMember.role).join(ProjectMember, ProjectMember.project_id == Project.id)
            .where(ProjectMember.user_id == user_id, ProjectMember.accepted_at.is_not(None), Project.deleted_at.is_(None))
            .order_by(Project.created_at.desc()))).all()  # fmt: skip
        limit = keypolicy.bound_project.get()
        return [(p, r) for p, r in rows if limit is None or p.id == limit]

    async def pending_invites(self, user_id: uuid.UUID) -> list[dict]:
        """Invitations waiting for this user to accept, newest first (so they can be seen on the dashboard)."""
        inviter = aliased(User)
        rows = (await self.db.execute(
            select(Project.id, Project.name, ProjectMember.role, ProjectMember.invited_at, inviter.display_name, inviter.email)
            .join(ProjectMember, ProjectMember.project_id == Project.id)
            .outerjoin(inviter, inviter.id == ProjectMember.invited_by)
            .where(ProjectMember.user_id == user_id, ProjectMember.accepted_at.is_(None), Project.deleted_at.is_(None))
            .order_by(ProjectMember.invited_at.desc()))).all()  # fmt: skip
        return [{"project_id": str(pid), "project_name": name, "role": role, "invited_at": at.isoformat() if at else None,
                 "invited_by": by_name or by_email} for pid, name, role, at, by_name, by_email in rows]

    async def get(self, user_id: uuid.UUID, project_id: uuid.UUID) -> tuple[Project, str]:
        role = await require_project(self.db, user_id, project_id, "viewer")
        return (await self.db.execute(select(Project).where(Project.id == project_id))).scalar_one(), role

    async def update(self, user_id: uuid.UUID, project_id: uuid.UUID, name: str | None, description: str | None,
                     goal: str | None = None, default_model: str | None = None) -> Project:
        await require_project(self.db, user_id, project_id, "editor")
        p = (await self.db.execute(select(Project).where(Project.id == project_id))).scalar_one()
        before = {"name": p.name, "description": p.description, "goal": p.goal}  # edits never overwrite: the audit row keeps the old text
        if name is not None:
            p.name = name.strip() or p.name
        if description is not None:
            p.description = description
        if goal is not None:
            p.goal = goal.strip() or None
        if default_model is not None:
            from app.ml.serving.catalog import require_model

            p.default_model = require_model(default_model).id if default_model.strip() else None
        await audit.record(self.db, user_id, "project", p.id, "update", before=before, after={"name": p.name, "description": p.description, "goal": p.goal})
        return p

    async def members(self, user_id: uuid.UUID, project_id: uuid.UUID) -> list[tuple[ProjectMember, User]]:
        await require_project(self.db, user_id, project_id, "viewer")
        return list((await self.db.execute(select(ProjectMember, User).join(User, User.id == ProjectMember.user_id)
                                           .where(ProjectMember.project_id == project_id))).all())  # fmt: skip

    async def invite(self, user_id: uuid.UUID, project_id: uuid.UUID, email: str, role: str) -> ProjectMember:
        await require_project(self.db, user_id, project_id, "owner")
        if role not in ("editor", "viewer"):
            raise Invalid("invite as editor or viewer; a project has one owner")
        target = (await self.db.execute(select(User).where(func.lower(User.email) == email.strip().lower(), User.deleted_at.is_(None)))).scalar_one_or_none()
        if target is None:
            raise NotFound("no user with that email has signed in yet")
        existing = (await self.db.execute(select(ProjectMember).where(ProjectMember.project_id == project_id, ProjectMember.user_id == target.id))).scalar_one_or_none()
        if existing:
            raise Conflict("already a member")
        m = ProjectMember(project_id=project_id, user_id=target.id, role=role, invited_by=user_id, invited_at=utcnow(), accepted_at=None)
        self.db.add(m)
        await audit.record(self.db, user_id, "project", project_id, "invite", after={"user_id": str(target.id), "role": role})
        return m

    async def accept_invite(self, user_id: uuid.UUID, project_id: uuid.UUID) -> None:
        m = (await self.db.execute(select(ProjectMember).where(ProjectMember.project_id == project_id, ProjectMember.user_id == user_id, ProjectMember.accepted_at.is_(None)))).scalar_one_or_none()
        if m is None:
            raise NotFound("no pending invitation")
        m.accepted_at = utcnow()
        await audit.record(self.db, user_id, "project", project_id, "accept_invite")

    async def set_role(self, user_id: uuid.UUID, project_id: uuid.UUID, member_id: uuid.UUID, role: str) -> None:
        await require_project(self.db, user_id, project_id, "owner")
        if role not in ("editor", "viewer"):
            raise Invalid("role must be editor or viewer")
        m = await self._member(project_id, member_id)
        if m.role == "owner":
            raise Conflict("the owner's role cannot change")
        before, m.role = m.role, role
        await audit.record(self.db, user_id, "project", project_id, "role", before={"role": before}, after={"role": role, "user_id": str(member_id)})

    async def remove_member(self, user_id: uuid.UUID, project_id: uuid.UUID, member_id: uuid.UUID) -> None:
        if member_id != user_id:  # leaving is always allowed; removing others is the owner's call
            await require_project(self.db, user_id, project_id, "owner")
        m = await self._member(project_id, member_id)
        if m.role == "owner":
            raise Conflict("the owner cannot be removed; delete the project instead")
        await self.db.delete(m)
        await audit.record(self.db, user_id, "project", project_id, "remove_member", before={"user_id": str(member_id)})

    async def _member(self, project_id: uuid.UUID, member_id: uuid.UUID) -> ProjectMember:
        m = (await self.db.execute(select(ProjectMember).where(ProjectMember.project_id == project_id, ProjectMember.user_id == member_id))).scalar_one_or_none()
        if m is None:
            raise NotFound("member not found")
        return m

    # ---- trash ---------------------------------------------------------------------------
    async def soft_delete(self, user_id: uuid.UUID, entity: str, entity_id: uuid.UUID) -> None:
        model = TRASHABLE.get(entity)
        if model is None:
            raise Invalid(f"cannot delete {entity!r}")
        row, project_id = await self._load_trashable(user_id, entity, entity_id)
        if getattr(row, "deleted_at", None) is not None:
            return
        await require_project(self.db, user_id, project_id, "owner" if entity == "project" else "editor") if project_id else None
        row.deleted_at = utcnow()
        await audit.record(self.db, user_id, entity, entity_id, "delete")

    async def restore(self, user_id: uuid.UUID, entity: str, entity_id: uuid.UUID) -> None:
        row, project_id = await self._load_trashable(user_id, entity, entity_id, include_deleted=True)
        if row.deleted_at is None:
            return
        if as_utc(row.deleted_at) < utcnow() - timedelta(days=get_settings().trash_retention_days):
            raise Conflict("past the 30-day Trash window")
        if project_id is not None:  # undoing a delete takes the same role as deleting
            role = await self._role_ignoring_delete(user_id, project_id)
            if role not in (("owner",) if entity == "project" else ("owner", "editor")):
                raise Forbidden(f"you need the {'owner' if entity == 'project' else 'editor'} role to restore this")
        row.deleted_at = None
        await audit.record(self.db, user_id, entity, entity_id, "restore")

    async def _load_trashable(self, user_id, entity, entity_id, include_deleted: bool = False):
        model = TRASHABLE.get(entity)
        if model is None:  # an unknown type is a bad request, never a server error
            raise Invalid(f"{entity!r} cannot be restored or deleted; trashable types: {sorted(TRASHABLE)}")
        row = (await self.db.execute(select(model).where(model.id == entity_id))).scalar_one_or_none()
        if row is None:
            raise NotFound(f"{entity} not found")
        project_id = entity_id if entity == "project" else getattr(row, "project_id", None)
        if entity == "chat_session" and row.user_id != user_id or entity == "chat_message" and not await self._owns_message(user_id, row):
            raise NotFound(f"{entity} not found")
        if project_id is not None:
            role = await get_role(self.db, user_id, project_id) if not include_deleted or entity != "project" else await self._role_ignoring_delete(user_id, project_id)
            if role is None:
                raise NotFound(f"{entity} not found")
        return row, project_id

    async def _role_ignoring_delete(self, user_id, project_id):
        return (await self.db.execute(select(ProjectMember.role).where(ProjectMember.project_id == project_id, ProjectMember.user_id == user_id))).scalar_one_or_none()

    async def _owns_message(self, user_id, msg) -> bool:
        s = (await self.db.execute(select(ChatSession.user_id).where(ChatSession.id == msg.session_id))).scalar_one_or_none()
        return s == user_id

    async def trash(self, user_id: uuid.UUID) -> list[dict]:
        """Everything the user soft-deleted that is still inside the 30-day window."""
        cutoff = utcnow() - timedelta(days=get_settings().trash_retention_days)
        out: list[dict] = []
        for entity, model in TRASHABLE.items():
            q = select(model).where(model.deleted_at.is_not(None), model.deleted_at >= cutoff)
            if entity == "project":
                q = q.join(ProjectMember, ProjectMember.project_id == Project.id).where(ProjectMember.user_id == user_id, ProjectMember.role == "owner")
            elif entity == "chat_session":
                q = q.where(ChatSession.user_id == user_id)
            elif entity == "chat_message":
                q = q.join(ChatSession, ChatSession.id == ChatMessage.session_id).where(ChatSession.user_id == user_id)
            else:
                q = q.join(ProjectMember, ProjectMember.project_id == model.project_id).where(ProjectMember.user_id == user_id, ProjectMember.accepted_at.is_not(None))
            for row in (await self.db.execute(q)).scalars():
                label = next((str(v) for v in (getattr(row, k, None) for k in ("name", "title", "label", "content")) if v), None)
                out.append({"entity": entity, "id": str(row.id), "name": label[:80] if label else None, "deleted_at": row.deleted_at.isoformat(),
                            "purges_at": (row.deleted_at + timedelta(days=get_settings().trash_retention_days)).isoformat()})  # fmt: skip
        return sorted(out, key=lambda r: r["deleted_at"], reverse=True)

    async def purge_expired(self) -> dict[str, int]:
        """Nightly purge job: hard-delete rows past the 30-day window. Molecules are shared, never purged."""
        cutoff = utcnow() - timedelta(days=get_settings().trash_retention_days)
        counts: dict[str, int] = {}
        order = ["chat_message", "chat_session", "report", "project_molecule", "project"]  # children before parents
        for entity in order:
            model = TRASHABLE[entity]
            res = await self.db.execute(delete(model).where(model.deleted_at.is_not(None), model.deleted_at < cutoff))
            counts[entity] = res.rowcount or 0
        return counts

    async def delete_account(self, user_id: uuid.UUID) -> None:
        """Everything the user owns is purged at once, and the deletion itself is logged."""
        await audit.record(self.db, user_id, "user", user_id, "delete_account")
        owned = (await self.db.execute(select(ProjectMember.project_id).where(ProjectMember.user_id == user_id, ProjectMember.role == "owner"))).scalars().all()
        for pid in owned:
            await self.db.execute(update(Project).where(Project.id == pid).values(deleted_at=utcnow() - timedelta(days=365)))
        await self.purge_expired()
        await self.db.execute(update(User).where(User.id == user_id).values(deleted_at=utcnow(), email=f"deleted-{user_id}@deleted.invalid", display_name=None))
        await self.db.execute(update(ApiKey).where(ApiKey.user_id == user_id, ApiKey.revoked_at.is_(None)).values(revoked_at=utcnow()))

    async def activity(self, user_id: uuid.UUID, project_id: uuid.UUID, limit: int = 100) -> list[AuditLog]:
        """The Activity view: a timeline over the audit log, no new backend."""
        await require_project(self.db, user_id, project_id, "viewer")
        q = select(AuditLog).where(AuditLog.entity_id == project_id).order_by(AuditLog.at.desc()).limit(min(limit, 500))
        return list((await self.db.execute(q)).scalars())

    # ---- comments ------------------------------------------------------------------------
    async def add_comment(self, user_id: uuid.UUID, project_id: uuid.UUID, entity_type: str, entity_id: uuid.UUID, body: str, parent_id: uuid.UUID | None = None) -> Comment:
        await require_project(self.db, user_id, project_id, "viewer")  # viewers can comment
        if entity_type not in COMMENTABLE:
            raise Invalid(f"cannot comment on {entity_type!r}")
        if not body.strip():
            raise Invalid("empty comment")
        if parent_id:
            parent = (await self.db.execute(select(Comment).where(Comment.id == parent_id, Comment.project_id == project_id))).scalar_one_or_none()
            if parent is None:
                raise NotFound("parent comment not found")
        c = Comment(project_id=project_id, entity_type=entity_type, entity_id=entity_id, author_id=user_id, parent_id=parent_id, body=body.strip())
        self.db.add(c)
        await self.db.flush()
        await audit.record(self.db, user_id, "comment", c.id, "create")
        return c

    async def comments(self, user_id: uuid.UUID, project_id: uuid.UUID, entity_type: str, entity_id: uuid.UUID) -> list[Comment]:
        await require_project(self.db, user_id, project_id, "viewer")
        q = select(Comment).where(Comment.project_id == project_id, Comment.entity_type == entity_type, Comment.entity_id == entity_id, Comment.deleted_at.is_(None)).order_by(Comment.created_at)
        return list((await self.db.execute(q)).scalars())

    async def edit_comment(self, user_id: uuid.UUID, project_id: uuid.UUID, comment_id: uuid.UUID, body: str) -> Comment:
        c = await self._comment(user_id, project_id, comment_id)
        if c.author_id != user_id:
            raise Forbidden("only the author can edit a comment")
        if not body.strip():
            raise Invalid("empty comment")
        await audit.record(self.db, user_id, "comment", c.id, "update", before={"body": c.body}, after={"body": body})
        c.body, c.edited_at = body.strip(), utcnow()
        return c

    async def delete_comment(self, user_id: uuid.UUID, project_id: uuid.UUID, comment_id: uuid.UUID) -> None:
        c = await self._comment(user_id, project_id, comment_id)
        role = await get_role(self.db, user_id, c.project_id)
        if c.author_id != user_id and ROLE_RANK.get(role or "", 0) < ROLE_RANK["owner"]:
            raise Forbidden("only the author or the owner can delete a comment")
        c.deleted_at = utcnow()
        await audit.record(self.db, user_id, "comment", c.id, "delete")

    async def _comment(self, user_id, project_id, comment_id) -> Comment:
        c = (await self.db.execute(select(Comment).where(Comment.id == comment_id, Comment.deleted_at.is_(None)))).scalar_one_or_none()
        if c is None or c.project_id != project_id or await get_role(self.db, user_id, c.project_id) is None:
            raise NotFound("comment not found")
        return c

    # ---- targets -------------------------------------------------------------------------
    async def create_target(self, user_id: uuid.UUID, project_id: uuid.UUID, name: str, uniprot_id: str | None, pdb_ids: list[str], notes: str | None = None) -> Target:
        await require_project(self.db, user_id, project_id, "editor")
        from app.clients.rcsb import valid_pdb_id

        clean_name = name.strip()
        if not clean_name:
            raise Invalid("a target needs a name")
        if len(pdb_ids) > 20:
            raise Invalid("a target can have at most 20 structures")
        structures = list(dict.fromkeys(valid_pdb_id(pdb_id) for pdb_id in pdb_ids))
        t = Target(project_id=project_id, name=clean_name, uniprot_id=uniprot_id.strip().upper() if uniprot_id else None, notes=notes)
        t.structures = [TargetStructure(pdb_id=pdb_id, source="rcsb") for pdb_id in structures]
        self.db.add(t)
        await self.db.flush()
        await audit.record(self.db, user_id, "target", t.id, "create", after={"name": t.name})
        return t

    async def targets(self, user_id: uuid.UUID, project_id: uuid.UUID) -> list[Target]:
        await require_project(self.db, user_id, project_id, "viewer")
        return list((await self.db.execute(select(Target).where(Target.project_id == project_id).order_by(Target.name))).scalars())

    async def target_workspace(self, user_id: uuid.UUID, project_id: uuid.UUID, target_id: uuid.UUID) -> dict:
        """One permission-checked view of the target's structures and linked research results."""
        from app.models.jobs import DockingRun, GenerationCandidate, GenerationRun, Job, TrainingRun
        from app.models.core import Molecule
        from app.services.literature import LiteratureService

        target = (await self.db.execute(select(Target).where(Target.id == target_id, Target.project_id == project_id))).scalar_one_or_none()
        if target is None:
            raise NotFound("target not found")
        await require_project(self.db, user_id, project_id, "viewer")

        dockings = (await self.db.execute(
            select(DockingRun, Job, Molecule)
            .join(Job, Job.id == DockingRun.job_id)
            .join(Molecule, Molecule.id == DockingRun.molecule_id)
            .where(DockingRun.target_id == target_id)
            .order_by(DockingRun.created_at.desc())
        )).all()
        generation_rows = (await self.db.execute(
            select(GenerationRun, Job)
            .join(Job, Job.id == GenerationRun.job_id)
            .where(GenerationRun.target_id == target_id)
            .order_by(GenerationRun.created_at.desc())
        )).all()
        generation_ids = [run.id for run, _ in generation_rows]
        candidates = (await self.db.execute(
            select(GenerationCandidate, Molecule)
            .join(Molecule, Molecule.id == GenerationCandidate.molecule_id)
            .where(GenerationCandidate.run_id.in_(generation_ids))
            .order_by(GenerationCandidate.score.desc())
        )).all() if generation_ids else []
        by_run: dict[uuid.UUID, list[dict]] = {run_id: [] for run_id in generation_ids}
        for candidate, molecule in candidates:
            by_run[candidate.run_id].append({
                "molecule_id": str(molecule.id),
                "smiles": molecule.canonical_smiles,
                "score": candidate.score,
                "passed_hard": candidate.passed_hard,
            })
        experiments = (await self.db.execute(
            select(TrainingRun, Job)
            .join(Job, Job.id == TrainingRun.job_id)
            .where(TrainingRun.target_id == target_id)
            .order_by(TrainingRun.created_at.desc())
        )).all()
        query = " ".join(part for part in (target.name, target.uniprot_id) if part)
        papers = await LiteratureService(self.db).search(query, k=10) if query else []
        return {
            "target": {
                "id": str(target.id),
                "name": target.name,
                "uniprot_id": target.uniprot_id,
                "notes": target.notes,
                "structures": [{"pdb_id": s.pdb_id, "label": s.label, "source": s.source} for s in target.structures],
            },
            "dockings": [{
                "run_id": str(run.id),
                "job_id": str(job.id),
                "status": job.status,
                "molecule_id": str(molecule.id),
                "smiles": molecule.canonical_smiles,
                "pdb_id": run.pdb_id,
                "best_score": run.best_score,
                "contacts": run.contacts,
            } for run, job, molecule in dockings],
            "generations": [{
                "run_id": str(run.id),
                "job_id": str(job.id),
                "status": job.status,
                "mode": run.start_mode,
                "candidate_count": len(by_run[run.id]),
                "candidates": by_run[run.id][:100],
            } for run, job in generation_rows],
            "experiments": [{
                "run_id": str(run.id),
                "job_id": str(job.id),
                "status": job.status,
                "property": run.property_key,
                "backend": run.backend,
                "metrics": run.metrics,
            } for run, job in experiments],
            "literature": papers,
        }


