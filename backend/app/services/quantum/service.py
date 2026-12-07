"""Quantum Lab (docs/design/quantum-lab.md). One "Run experiment" trains the quantum model *and* its
classical twin; a real-hardware run waits for approval; a sweep fans out into one run per point per seed."""

from __future__ import annotations

from sqlalchemy.ext.asyncio import AsyncSession

from app.services.quantum.promotion import PromotionMixin
from app.services.quantum.runs import RunsMixin
from app.services.quantum.sweeps import SweepsMixin
from app.services.quantum.testing import TestingMixin


class QuantumService(RunsMixin, TestingMixin, SweepsMixin, PromotionMixin):
    def __init__(self, db: AsyncSession):
        self.db = db
