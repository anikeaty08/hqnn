"""Optional PostgreSQL-only migration contracts; set TEST_POSTGRES_URL to run them."""

from __future__ import annotations

import os
import uuid

import pytest
from sqlalchemy import update
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.models.core import Molecule, User
from app.models.ml import PredictionRun


@pytest.mark.asyncio
async def test_prediction_run_rows_are_database_immutable():
    dsn = os.getenv("TEST_POSTGRES_URL")
    if not dsn:
        pytest.skip("set TEST_POSTGRES_URL to run PostgreSQL migration contracts")
    engine = create_async_engine(dsn)
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    async with sessions.begin() as db:
        user = User(cognito_sub=f"immutability-{uuid.uuid4()}", email=f"{uuid.uuid4()}@example.test")
        molecule = Molecule(inchikey="ABCDEFGHIJKLMN-ABCDEFGHIJ-A", canonical_smiles="CCO", formula="C2H6O")
        db.add_all([user, molecule])
        await db.flush()
        run = PredictionRun(molecule_id=molecule.id, requested_by=user.id, config={})
        db.add(run)
        await db.flush()
        run_id = run.id
    try:
        async with sessions() as db:
            with pytest.raises(DBAPIError, match="append-only"):
                await db.execute(update(PredictionRun).where(PredictionRun.id == run_id).values(in_domain=True))
            await db.rollback()
    finally:
        async with sessions.begin() as db:
            await db.delete(await db.get(PredictionRun, run_id))
            await db.delete(await db.get(Molecule, molecule.id))
            await db.delete(await db.get(User, user.id))
        await engine.dispose()
