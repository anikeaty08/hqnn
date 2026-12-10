"""Persisting constraint sets and evaluations (constraints.md). The pure logic is `chem.constraints`;
this layer maps it to `constraint_sets` / `constraint_rules` / `constraint_evaluations` /
`constraint_evaluation_results`, and seeds the built-in presets."""

from __future__ import annotations

import uuid

from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.chem import constraints as cons
from app.core.deps import require_project
from app.core.errors import Invalid, NotFound
from app.models.constraints import ConstraintEvaluation, ConstraintEvaluationResult, ConstraintRule, ConstraintSet
from app.services import audit


def to_rule(row: ConstraintRule) -> cons.Rule:
    return cons.Rule(row.property_key, row.kind, row.operator, row.value_min, row.value_max, row.weight or 1.0, row.direction, str(row.id))


class ConstraintService:
    def __init__(self, db: AsyncSession):
        self.db = db

    async def seed_presets(self) -> int:
        """Idempotent: global presets (project_id NULL) for Drug-like, Oral drug, CNS-active."""
        n = 0
        for name, rules in cons.PRESETS.items():
            exists = (await self.db.execute(select(ConstraintSet.id).where(ConstraintSet.project_id.is_(None), ConstraintSet.name == name))).scalar_one_or_none()
            if exists:
                continue
            await self._insert(None, name, rules, None)
            n += 1
        return n

    async def _insert(self, project_id, name, rules: list[cons.Rule], user_id) -> ConstraintSet:
        cs = ConstraintSet(project_id=project_id, name=name, created_by=user_id)
        cs.rules = [ConstraintRule(property_key=r.property_key, kind=r.kind, operator=r.operator, value_min=r.value_min,
                                   value_max=r.value_max, weight=r.weight if r.kind == "soft" else None, direction=r.direction) for r in rules]  # fmt: skip
        self.db.add(cs)
        await self.db.flush()
        return cs

    async def create(self, user_id: uuid.UUID, project_id: uuid.UUID | None, name: str | None, rules: list[cons.Rule]) -> ConstraintSet:
        """`name=None` makes an ad hoc set (never in the preset list); a name makes a preset."""
        if project_id is not None:
            await require_project(self.db, user_id, project_id, "editor")
        elif name is not None:
            raise Invalid("a named preset must belong to a project")
        if not rules:
            raise Invalid("a constraint set needs at least one rule")
        cs = await self._insert(project_id, name, rules, user_id)
        await audit.record(self.db, user_id, "constraint_set", cs.id, "create", after={"name": name, "rules": len(rules)})
        return cs

    async def get(self, user_id: uuid.UUID, set_id: uuid.UUID) -> ConstraintSet:
        cs = (await self.db.execute(select(ConstraintSet).where(ConstraintSet.id == set_id))).scalar_one_or_none()
        if cs is None:
            raise NotFound("constraint set not found")
        if cs.project_id is not None:
            await require_project(self.db, user_id, cs.project_id, "viewer")
        elif cs.created_by is not None and cs.created_by != user_id and cs.name is None:
            raise NotFound("constraint set not found")  # someone else's ad hoc set
        return cs

    async def list_presets(self, user_id: uuid.UUID, project_id: uuid.UUID | None) -> list[ConstraintSet]:
        q = select(ConstraintSet).where(ConstraintSet.name.is_not(None))
        if project_id is not None:
            await require_project(self.db, user_id, project_id, "viewer")
            q = q.where(or_(ConstraintSet.project_id.is_(None), ConstraintSet.project_id == project_id))
        else:
            q = q.where(ConstraintSet.project_id.is_(None))
        return list((await self.db.execute(q.order_by(ConstraintSet.name))).scalars())

    async def rules_of(self, set_id: uuid.UUID) -> list[cons.Rule]:
        rows = (await self.db.execute(select(ConstraintRule).where(ConstraintRule.constraint_set_id == set_id))).scalars().all()
        return [to_rule(r) for r in rows]

    async def evaluate_and_store(self, set_id: uuid.UUID, molecule_id: uuid.UUID, prediction_run_id: uuid.UUID,
                                 values: dict[str, float | None]) -> tuple[ConstraintEvaluation, cons.Evaluation]:  # fmt: skip
        """Pass/fail is never baked into the prediction: it is a separate evaluation row (the event)
        with one result row per rule (what powers "why did this fail")."""
        rules = await self.rules_of(set_id)
        ev = cons.evaluate(rules, values)
        row = ConstraintEvaluation(constraint_set_id=set_id, molecule_id=molecule_id, prediction_run_id=prediction_run_id,
                                   passed_hard=ev.passed_hard, soft_score=ev.soft_score)  # fmt: skip
        self.db.add(row)
        await self.db.flush()
        for r in ev.results:
            self.db.add(ConstraintEvaluationResult(evaluation_id=row.id, rule_id=uuid.UUID(r.rule.id), actual_value=r.actual, passed=r.passed))
        return row, ev
