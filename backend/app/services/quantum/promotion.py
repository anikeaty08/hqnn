"""Promotion replaces the model every account's predictions use, so it is a platform decision, not a
project one: only platform admins (PLATFORM_ADMIN_EMAILS) may do it."""

from __future__ import annotations

import uuid

from sqlalchemy import select

from app.clients.storage import get_storage
from app.config import get_settings
from app.core.errors import Conflict, Forbidden
from app.ml.model_store import push_version
from app.ml.registry import Registry, RegistryError
from app.ml.serving import catalog
from app.ml.serving.sync import publish_pointer
from app.models.core import User
from app.models.ml import MLModel
from app.services import audit


def is_platform_admin(email: str | None) -> bool:
    s = get_settings()
    admins = {e.strip().lower() for e in s.platform_admin_emails.split(",") if e.strip()}
    if not admins:  # a developer's own machine; a deployed server with no admins listed has none
        return s.app_env in ("local", "test")
    return (email or "").lower() in admins


class PromotionMixin:
    async def promote(self, user_id: uuid.UUID, run_id: uuid.UUID, override: bool = False) -> dict:
        """Promote only if the candidate beats production on the validation split. The UI shows the
        per-task table and `reason` when it does not; `override` is an explicit, audited choice."""
        run = await self._run(user_id, run_id, "owner")
        email = (await self.db.execute(select(User.email).where(User.id == user_id))).scalar_one_or_none()
        if not is_platform_admin(email):
            raise Forbidden("promoting changes the model for everyone, so only a platform admin can do it; your run stays testable here")
        if (run.settings or {}).get("focus"):
            raise Conflict("this run learned one property only, so it cannot replace the full model; train with all properties to promote")
        version = (run.metrics or {}).get("registry_version")
        if not version:
            raise Conflict("this run has no trained model to promote (it may still be running)")
        root = catalog.registry_root()
        try:
            decision = Registry(root).promote("hqnn", version, override=override)
        except RegistryError as exc:
            raise Conflict(str(exc)) from exc
        if decision.promote:
            storage = get_storage()  # every server follows the shared pointer (app.ml.model_sync)
            await push_version(storage, root, "hqnn", version)
            await publish_pointer(storage, "hqnn", version)
            m = MLModel(name="hqnn", version=version, kind="hqnn", status="production", artifact_uri=str(root / "hqnn" / version))
            old = (await self.db.execute(select(MLModel).where(MLModel.name == "hqnn", MLModel.status == "production"))).scalars().all()
            for o in old:
                o.status = "archived"
            self.db.add(m)
            await self.db.flush()
            run.promoted_model_id = m.id
            await audit.record(self.db, user_id, "training_run", run.id, "promote", after={"version": version, "override": override})
        return decision.as_dict()
