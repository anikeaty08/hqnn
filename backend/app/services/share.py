"""Read-only share links (README "Projects & Sharing"): a token (stored hashed) that grants *read*
access to exactly one project, report or molecule — enforced by a CHECK that exactly one is set."""

from __future__ import annotations

import uuid
from datetime import timedelta

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import require_project
from app.core.errors import Invalid, NotFound
from app.core.security import hash_secret, new_share_token
from app.models.base import as_utc, utcnow
from app.models.core import Molecule, Project
from app.models.support import Report, ShareLink
from app.services import audit

MAX_DAYS = 365


class ShareService:
    def __init__(self, db: AsyncSession):
        self.db = db

    async def create(self, user_id: uuid.UUID, project_id: uuid.UUID | None = None, report_id: uuid.UUID | None = None, molecule_id: uuid.UUID | None = None,
                     days: int | None = 30) -> tuple[ShareLink, str]:  # fmt: skip
        if sum(x is not None for x in (project_id, report_id, molecule_id)) != 1:
            raise Invalid("share exactly one of: project, report, molecule")
        if days is not None and not 1 <= days <= MAX_DAYS:
            raise Invalid(f"expiry must be 1-{MAX_DAYS} days")
        if project_id:
            await require_project(self.db, user_id, project_id, "owner")
        if report_id:
            rep = (await self.db.execute(select(Report).where(Report.id == report_id, Report.deleted_at.is_(None)))).scalar_one_or_none()
            if rep is None:
                raise NotFound("report not found")
            await require_project(self.db, user_id, rep.project_id, "editor")
        if molecule_id:
            if (await self.db.execute(select(Molecule.id).where(Molecule.id == molecule_id))).scalar_one_or_none() is None:
                raise NotFound("molecule not found")
        token, digest = new_share_token()
        link = ShareLink(token_hash=digest, project_id=project_id, report_id=report_id, molecule_id=molecule_id, created_by=user_id,
                         expires_at=utcnow() + timedelta(days=days) if days else None)  # fmt: skip
        self.db.add(link)
        await self.db.flush()
        await audit.record(self.db, user_id, "share_link", link.id, "create")
        return link, token

    async def resolve(self, token: str) -> dict:
        """Public (no login). An unknown, expired or revoked token is a 404 — all look the same."""
        link = (await self.db.execute(select(ShareLink).where(ShareLink.token_hash == hash_secret(token)))).scalar_one_or_none()
        now = utcnow()
        if link is None or link.revoked_at is not None or (link.expires_at is not None and as_utc(link.expires_at) < now):
            raise NotFound("link not found")
        if link.molecule_id:
            m = (await self.db.execute(select(Molecule).where(Molecule.id == link.molecule_id))).scalar_one()
            return {"kind": "molecule", "smiles": m.canonical_smiles, "inchikey": m.inchikey, "name": m.name}
        if link.report_id:
            r = (await self.db.execute(select(Report).where(Report.id == link.report_id, Report.deleted_at.is_(None)))).scalar_one_or_none()
            if r is None:
                raise NotFound("link not found")
            return {"kind": "report", "title": r.title, "content": r.content}
        p = (await self.db.execute(select(Project).where(Project.id == link.project_id, Project.deleted_at.is_(None)))).scalar_one_or_none()
        if p is None:
            raise NotFound("link not found")
        return {"kind": "project", "name": p.name, "description": p.description}

    async def revoke(self, user_id: uuid.UUID, link_id: uuid.UUID) -> None:
        link = (await self.db.execute(select(ShareLink).where(ShareLink.id == link_id, ShareLink.created_by == user_id))).scalar_one_or_none()
        if link is None:
            raise NotFound("link not found")
        link.revoked_at = link.revoked_at or utcnow()
        await audit.record(self.db, user_id, "share_link", link.id, "revoke")
