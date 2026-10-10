"""Model rows follow the file registry's production pointers; predictions link to the right model."""

import json

import pytest
from sqlalchemy import select

from app.core.db import session_scope
from app.ml import register
from app.models.ml import MLModel


def put(root, name, version, auc=0.8):
    d = root / name / version
    d.mkdir(parents=True, exist_ok=True)
    (d / "metrics.json").write_text(json.dumps({"val": {"herg": {"roc_auc": auc}, "logs": {"r2": 0.5}}, "test": {"herg": {"roc_auc": auc - 0.02}}}))
    (root / name / "PRODUCTION").write_text(version + "\n")


async def rows():
    async with session_scope() as db:
        return [(m.name, m.version, m.status) for m in (await db.execute(select(MLModel).order_by(MLModel.name, MLModel.version))).scalars()]


async def test_sync_registers_both_models_is_idempotent_and_archives_the_old_version(db_engine, tmp_path, monkeypatch):
    monkeypatch.setattr(register, "registry_root", lambda: tmp_path)
    assert await register.sync() == []  # nothing promoted yet
    put(tmp_path, "hqnn", "v1")
    put(tmp_path, "hqnn-classical", "v1c")
    assert sorted(await register.sync()) == ["hqnn-classical/v1c", "hqnn/v1"]
    assert await register.sync() == []  # second run changes nothing
    async with session_scope() as db:
        q = (await db.execute(select(MLModel).where(MLModel.name == "hqnn"))).scalar_one()
    assert q.kind == "hqnn" and q.metrics["val"]["mean_roc_auc"] == 0.8 and q.metrics["test"]["tasks"] == 1 and q.promoted_at
    put(tmp_path, "hqnn", "v2", auc=0.85)
    assert await register.sync() == ["hqnn/v2"]
    assert await rows() == [("hqnn", "v1", "archived"), ("hqnn", "v2", "production"), ("hqnn-classical", "v1c", "production")]


async def test_a_run_links_to_the_model_that_made_its_numbers(client, users, fake_engine, tmp_path, monkeypatch):
    from tests.conftest import auth

    monkeypatch.setattr(register, "registry_root", lambda: tmp_path)
    put(tmp_path, "hqnn", "vq")
    put(tmp_path, "hqnn-classical", "vc")  # registered second, so it is the newest row
    await register.sync()
    r = await client.post("/predict", json={"smiles": "CCO", "model": "quantum"}, headers=auth("alice"))
    assert r.status_code == 200
    from app.models.ml import PredictionRun

    async with session_scope() as db:
        run = (await db.execute(select(PredictionRun).order_by(PredictionRun.created_at.desc()).limit(1))).scalar_one()
        model = await db.get(MLModel, run.model_id)
    assert (model.name, model.version) == ("hqnn", "vq")


_ = pytest
