from __future__ import annotations

import uuid

from fastapi import APIRouter, Query, Response
from pydantic import BaseModel, EmailStr, Field

from app.agents.project_context import ProjectKnowledge
from app.core.deps import Db, User_
from app.services.exports import ExportService
from app.services.molecules import MoleculeService
from app.services.projects import ProjectService

router = APIRouter(prefix="/projects", tags=["projects"])


class ProjectIn(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=5000)


class ProjectPatch(BaseModel):
    name: str | None = Field(default=None, max_length=200)
    description: str | None = Field(default=None, max_length=5000)
    ai_instructions: str | None = Field(default=None, max_length=8000)  # "" clears them


class DocumentIn(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    content: str = Field(min_length=1, max_length=200_000)


class InviteIn(BaseModel):
    email: EmailStr
    role: str = Field(pattern="^(editor|viewer)$")


class RoleIn(BaseModel):
    role: str = Field(pattern="^(editor|viewer)$")


class CommentIn(BaseModel):
    entity_type: str
    entity_id: uuid.UUID
    body: str = Field(min_length=1, max_length=5000)
    parent_id: uuid.UUID | None = None


class CommentPatch(BaseModel):
    body: str = Field(min_length=1, max_length=5000)


class TargetIn(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    uniprot_id: str | None = Field(default=None, max_length=20)
    pdb_ids: list[str] = Field(default_factory=list, max_length=20)
    notes: str | None = None


class AddMoleculeIn(BaseModel):
    smiles: str = Field(min_length=1, max_length=5000)
    name: str | None = Field(default=None, max_length=300)
    label: str | None = Field(default=None, max_length=200)
    notes: str | None = None


class StageIn(BaseModel):
    stage: str


def _project(p, role: str) -> dict:
    return {"id": str(p.id), "name": p.name, "description": p.description, "ai_instructions": p.ai_instructions, "role": role,
            "created_at": p.created_at.isoformat()}  # fmt: skip


def _document(d, full: bool = False) -> dict:
    out = {"id": str(d.id), "title": d.title, "chars": len(d.content), "created_at": d.created_at.isoformat(),
           "created_by": str(d.created_by) if d.created_by else None}  # fmt: skip
    if full:
        out["content"] = d.content
    else:
        out["preview"] = d.content[:240]
    return out


@router.post("", status_code=201)
async def create(body: ProjectIn, user: User_, db: Db) -> dict:
    return _project(await ProjectService(db).create(user.id, body.name, body.description), "owner")


@router.get("")
async def list_projects(user: User_, db: Db) -> list[dict]:
    return [_project(p, r) for p, r in await ProjectService(db).list(user.id)]


@router.get("/invitations")
async def invitations(user: User_, db: Db) -> list[dict]:
    """Projects this user has been invited to and has not accepted yet."""
    return await ProjectService(db).pending_invites(user.id)


@router.get("/trash")
async def trash(user: User_, db: Db) -> list[dict]:
    return await ProjectService(db).trash(user.id)


@router.post("/trash/{entity}/{entity_id}/restore", status_code=204)
async def restore(entity: str, entity_id: uuid.UUID, user: User_, db: Db) -> None:
    await ProjectService(db).restore(user.id, entity, entity_id)


@router.delete("/trash/{entity}/{entity_id}", status_code=204, name="soft_delete")
async def soft_delete(entity: str, entity_id: uuid.UUID, user: User_, db: Db) -> None:
    await ProjectService(db).soft_delete(user.id, entity, entity_id)


@router.get("/{project_id}")
async def get(project_id: uuid.UUID, user: User_, db: Db) -> dict:
    p, role = await ProjectService(db).get(user.id, project_id)
    return _project(p, role)


@router.patch("/{project_id}")
async def patch(project_id: uuid.UUID, body: ProjectPatch, user: User_, db: Db) -> dict:
    p = await ProjectService(db).update(user.id, project_id, body.name, body.description)
    if body.ai_instructions is not None:
        p = await ProjectKnowledge(db).set_instructions(user.id, project_id, body.ai_instructions)
    _, role = await ProjectService(db).get(user.id, project_id)
    return _project(p, role)


# --- project knowledge: reference documents both assistants read in this project's chats and runs ---
@router.get("/{project_id}/knowledge")
async def list_knowledge(project_id: uuid.UUID, user: User_, db: Db) -> list[dict]:
    return [_document(d) for d in await ProjectKnowledge(db).list(user.id, project_id)]


@router.post("/{project_id}/knowledge", status_code=201)
async def add_knowledge(project_id: uuid.UUID, body: DocumentIn, user: User_, db: Db) -> dict:
    return _document(await ProjectKnowledge(db).add(user.id, project_id, body.title, body.content))


@router.get("/{project_id}/knowledge/{doc_id}")
async def get_knowledge(project_id: uuid.UUID, doc_id: uuid.UUID, user: User_, db: Db) -> dict:
    return _document(await ProjectKnowledge(db).get(user.id, project_id, doc_id), full=True)


@router.delete("/{project_id}/knowledge/{doc_id}", status_code=204)
async def delete_knowledge(project_id: uuid.UUID, doc_id: uuid.UUID, user: User_, db: Db) -> None:
    await ProjectKnowledge(db).delete(user.id, project_id, doc_id)


@router.get("/{project_id}/members")
async def members(project_id: uuid.UUID, user: User_, db: Db) -> list[dict]:
    return [{"user_id": str(m.user_id), "email": u.email, "role": m.role, "accepted": m.accepted_at is not None} for m, u in await ProjectService(db).members(user.id, project_id)]


@router.post("/{project_id}/members", status_code=201)
async def invite(project_id: uuid.UUID, body: InviteIn, user: User_, db: Db) -> dict:
    m = await ProjectService(db).invite(user.id, project_id, body.email, body.role)
    return {"user_id": str(m.user_id), "role": m.role, "accepted": False}


@router.post("/{project_id}/accept", status_code=204)
async def accept(project_id: uuid.UUID, user: User_, db: Db) -> None:
    await ProjectService(db).accept_invite(user.id, project_id)


@router.put("/{project_id}/members/{member_id}", status_code=204)
async def set_role(project_id: uuid.UUID, member_id: uuid.UUID, body: RoleIn, user: User_, db: Db) -> None:
    await ProjectService(db).set_role(user.id, project_id, member_id, body.role)


@router.delete("/{project_id}/members/{member_id}", status_code=204)
async def remove_member(project_id: uuid.UUID, member_id: uuid.UUID, user: User_, db: Db) -> None:
    await ProjectService(db).remove_member(user.id, project_id, member_id)


@router.get("/{project_id}/activity")
async def activity(project_id: uuid.UUID, user: User_, db: Db, limit: int = Query(100, le=500)) -> list[dict]:
    rows = await ProjectService(db).activity(user.id, project_id, limit)
    return [{"at": r.at.isoformat(), "actor_id": str(r.actor_id) if r.actor_id else None, "actor_kind": r.actor_kind, "action": r.action, "entity_type": r.entity_type, "before": r.before, "after": r.after} for r in rows]


@router.post("/{project_id}/comments", status_code=201)
async def add_comment(project_id: uuid.UUID, body: CommentIn, user: User_, db: Db) -> dict:
    c = await ProjectService(db).add_comment(user.id, project_id, body.entity_type, body.entity_id, body.body, body.parent_id)
    return {"id": str(c.id), "body": c.body, "author_id": str(c.author_id), "parent_id": str(c.parent_id) if c.parent_id else None}


@router.get("/{project_id}/comments")
async def list_comments(project_id: uuid.UUID, entity_type: str, entity_id: uuid.UUID, user: User_, db: Db) -> list[dict]:
    return [{"id": str(c.id), "body": c.body, "author_id": str(c.author_id), "parent_id": str(c.parent_id) if c.parent_id else None, "created_at": c.created_at.isoformat(),
             "edited": c.edited_at is not None} for c in await ProjectService(db).comments(user.id, project_id, entity_type, entity_id)]  # fmt: skip


@router.patch("/{project_id}/comments/{comment_id}")
async def edit_comment(project_id: uuid.UUID, comment_id: uuid.UUID, body: CommentPatch, user: User_, db: Db) -> dict:
    c = await ProjectService(db).edit_comment(user.id, project_id, comment_id, body.body)
    return {"id": str(c.id), "body": c.body, "edited": True}


@router.delete("/{project_id}/comments/{comment_id}", status_code=204)
async def delete_comment(project_id: uuid.UUID, comment_id: uuid.UUID, user: User_, db: Db) -> None:
    await ProjectService(db).delete_comment(user.id, project_id, comment_id)


@router.post("/{project_id}/targets", status_code=201)
async def create_target(project_id: uuid.UUID, body: TargetIn, user: User_, db: Db) -> dict:
    t = await ProjectService(db).create_target(user.id, project_id, body.name, body.uniprot_id, body.pdb_ids, body.notes)
    return {"id": str(t.id), "name": t.name, "structures": [s.pdb_id for s in t.structures]}


@router.get("/{project_id}/targets")
async def targets(project_id: uuid.UUID, user: User_, db: Db) -> list[dict]:
    return [{"id": str(t.id), "name": t.name, "uniprot_id": t.uniprot_id, "structures": [s.pdb_id for s in t.structures]} for t in await ProjectService(db).targets(user.id, project_id)]


@router.get("/{project_id}/targets/{target_id}/workspace")
async def target_workspace(project_id: uuid.UUID, target_id: uuid.UUID, user: User_, db: Db) -> dict:
    return await ProjectService(db).target_workspace(user.id, project_id, target_id)


@router.post("/{project_id}/molecules", status_code=201)
async def add_molecule(project_id: uuid.UUID, body: AddMoleculeIn, user: User_, db: Db) -> dict:
    from app.core.deps import require_project

    await require_project(db, user.id, project_id, "editor")
    svc = MoleculeService(db)
    m = await svc.get_or_create(body.smiles, body.name)
    pm = await svc.add_to_project(project_id, m.id, user.id, body.label, body.notes)
    return {"molecule_id": str(m.id), "smiles": m.canonical_smiles, "inchikey": m.inchikey, "stage": pm.stage}


@router.get("/{project_id}/board")
async def board(project_id: uuid.UUID, user: User_, db: Db) -> dict:
    """The Discovery Board: one column per funnel stage, molecules as cards."""
    from sqlalchemy import select

    from app.core.deps import require_project
    from app.models.core import STAGES, Molecule, ProjectMolecule

    await require_project(db, user.id, project_id, "viewer")
    rows = (await db.execute(select(ProjectMolecule, Molecule).join(Molecule, Molecule.id == ProjectMolecule.molecule_id).where(ProjectMolecule.project_id == project_id, ProjectMolecule.deleted_at.is_(None)))).all()
    cols: dict[str, list] = {s: [] for s in STAGES}
    for pm, m in rows:
        cols[pm.stage].append({"molecule_id": str(m.id), "smiles": m.canonical_smiles, "name": m.name, "label": pm.label})
    return {"stages": list(STAGES), "columns": cols}


@router.put("/{project_id}/molecules/{molecule_id}/stage")
async def set_stage(project_id: uuid.UUID, molecule_id: uuid.UUID, body: StageIn, user: User_, db: Db) -> dict:
    """The backend of a drag on the board: update `stage`, write a `stage_history` row."""
    from app.core.deps import require_project

    await require_project(db, user.id, project_id, "editor")
    pm = await MoleculeService(db).set_stage(project_id, molecule_id, body.stage, user.id)
    return {"molecule_id": str(molecule_id), "stage": pm.stage}


@router.get("/{project_id}/export")
async def export(project_id: uuid.UUID, user: User_, db: Db, format: str = "csv", stage: str | None = None) -> Response:  # noqa: A002
    content, media, name = await ExportService(db).project_molecules(user.id, project_id, format, stage)
    return Response(content, media_type=media, headers={"Content-Disposition": f'attachment; filename="{name}"'})
