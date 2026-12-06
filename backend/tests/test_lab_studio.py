import json
import random
import shutil
import subprocess
import sys
import uuid
from pathlib import Path

import numpy as np
import pytest
from sqlalchemy import select

from app.core.db import session_scope
from app.core.errors import Conflict, Invalid, NotFound
from app.models.jobs import Job, TrainingRun
from app.services.projects import ProjectService
from app.services.quantum import LabConfig, QuantumService


async def proj(users, who="alice"):
    async with session_scope() as db:
        return (await ProjectService(db).create(users[who], "P")).id


# ---------------- Quantum Lab ----------------
def test_lab_config_validation():
    for bad in (dict(property_key="nope"), dict(property_key="herg", feature_map="x"), dict(property_key="herg", train_fraction=0), dict(property_key="herg", epochs=0),
                dict(property_key="herg", backend="real_hardware", device_arn="a", epochs=50), dict(property_key="herg", backend="real_hardware", device_arn="a", qubits=10)):  # fmt: skip
        with pytest.raises(Invalid):
            LabConfig(**bad).validate()
    LabConfig("herg", backend="real_hardware", device_arn="arn:x", epochs=2).validate()


def test_preview_and_estimate(users=None):
    from app.ml.circuit import CircuitConfig

    pv = QuantumService.preview(CircuitConfig(feature_map="zz", n_qubits=4, n_layers=2))
    assert pv["svg"].startswith("<svg") and pv["stats"]["params"] == 24
    est = QuantumService(None).estimate(LabConfig("herg", backend="real_hardware", device_arn="arn:aws:braket:us-west-1::device/qpu/rigetti/Ankaa-3", epochs=2, shots=100))
    assert est["requires_approval"] and est["hardware"]["est_cents"] > 0 and est["hardware"]["tasks"] > 0
    assert "hardware" not in QuantumService(None).estimate(LabConfig("herg")) and not QuantumService(None).estimate(LabConfig("herg"))["requires_approval"]


async def test_simulator_run_enqueues_and_hardware_run_waits_for_an_explicit_approval(users):
    from app.clients.queue import get_queue

    pid = await proj(users)
    async with session_scope() as db:
        run, job = await QuantumService(db).start(users["alice"], pid, LabConfig("herg"))
        sim_job = job.id
    assert get_queue().depth("heavy") == 1 and (await _status(sim_job)) == "queued"
    async with session_scope() as db:
        run, job = await QuantumService(db).start(users["alice"], pid, LabConfig("herg", backend="real_hardware", device_arn="arn:aws:braket:us-west-1::device/qpu/rigetti/Ankaa-3", epochs=2))
        hw_run, hw_job = run.id, job.id
    assert await _status(hw_job) == "awaiting_approval" and get_queue().depth("heavy") == 1  # not sent
    async with session_scope() as db:
        with pytest.raises(NotFound):
            await QuantumService(db).approve_hardware(users["eve"], hw_run)
        await QuantumService(db).approve_hardware(users["alice"], hw_run)
    import asyncio

    await asyncio.sleep(0.05)
    async with session_scope() as db:
        tr = (await db.execute(select(TrainingRun).where(TrainingRun.id == hw_run))).scalar_one()
    assert tr.approved_by == users["alice"] and tr.approved_at and await _status(hw_job) == "queued" and get_queue().depth("heavy") == 2
    async with session_scope() as db:
        with pytest.raises(Conflict):
            await QuantumService(db).approve_hardware(users["alice"], hw_run)  # approval is one-time


async def test_viewers_cannot_start_runs(users):
    from app.core.errors import Forbidden

    pid = await proj(users)
    async with session_scope() as db:
        s = ProjectService(db)
        await s.invite(users["alice"], pid, "bob@example.com", "viewer")
        await s.accept_invite(users["bob"], pid)
    async with session_scope() as db:
        with pytest.raises(Forbidden):
            await QuantumService(db).start(users["bob"], pid, LabConfig("herg"))
        with pytest.raises(NotFound):
            await QuantumService(db).start(users["eve"], pid, LabConfig("herg"))


async def test_sweep_fans_out_one_run_per_point_per_seed_and_validates(users):
    pid = await proj(users)
    base = LabConfig("herg")
    async with session_scope() as db:
        out = await QuantumService(db).create_sweep(users["alice"], pid, base, "qubits", [4, 6, 8], 2)
        sweep_id = uuid.UUID(out["sweep_id"])
    assert out["n_runs"] == 6
    async with session_scope() as db:
        runs = (await db.execute(select(TrainingRun).where(TrainingRun.sweep_id == sweep_id))).scalars().all()
    assert sorted((r.sweep_point_index, r.qubits, r.seed) for r in runs) == [(0, 4, 0), (0, 4, 1), (1, 6, 0), (1, 6, 1), (2, 8, 0), (2, 8, 1)]  # fmt: skip
    async with session_scope() as db:
        q = QuantumService(db)
        for kw in (dict(varying_param="learning_rate", values=[1], seeds=1), dict(varying_param="qubits", values=[], seeds=1), dict(varying_param="qubits", values=[4], seeds=0),
                        dict(varying_param="qubits", values=list(range(1, 20)), seeds=10), dict(varying_param="backend", values=["simulator", "real_hardware"], seeds=1)):  # fmt: skip
            with pytest.raises(Invalid):
                await q.create_sweep(users["alice"], pid, base, **kw)
        # sweeps bypass the per-user concurrency cap by design (many runs), and results group by point with mean/std
        for r in (await db.execute(select(TrainingRun).where(TrainingRun.sweep_id == sweep_id))).scalars():  # reload: `runs` is detached
            r.metrics = {"quantum": {"primary": 0.7 + 0.01 * r.qubits}, "classical": {"primary": 0.7}}
    async with session_scope() as db:
        res = await QuantumService(db).sweep_results(users["alice"], sweep_id)
        with pytest.raises(NotFound):
            await QuantumService(db).sweep_results(users["eve"], sweep_id)
    assert [p["point"] for p in res["points"]] == ["4", "6", "8"] and res["points"][2]["quantum"]["mean"] == pytest.approx(0.78) and res["points"][0]["quantum"]["n"] == 2


async def test_noise_sweep_switches_the_backend(users):
    assert QuantumService._apply(LabConfig("herg"), "noise_p", 0.05, 1).backend == "noisy_simulator"
    assert QuantumService._apply(LabConfig("herg"), "noise_p", 0.0, 1).backend == "simulator"
    assert QuantumService._apply(LabConfig("herg"), "layers", "3", 2).layers == 3


async def test_promotion_is_refused_unless_it_beats_production_and_override_is_audited(users, tmp_path, monkeypatch):
    from app.config import get_settings
    from app.ml.registry import ModelCard, Registry

    monkeypatch.setattr(get_settings(), "registry_dir", str(tmp_path))
    reg = Registry(tmp_path)

    def make(auc):
        v = reg.new_version("hqnn")
        d = tmp_path / "hqnn" / v
        d.mkdir(parents=True)
        (d / "metrics.json").write_text(json.dumps({"val": {"herg": {"roc_auc": auc}}}))
        (d / "card.json").write_text(ModelCard("hqnn", v, "candidate", "now", "sha", "abc", 1, [0], {}, {}).to_json())
        return v

    pid = await proj(users)
    runs = []
    for auc in (0.80, 0.70):
        v = make(auc)
        async with session_scope() as db:
            run, _ = await QuantumService(db).start(users["alice"], pid, LabConfig("herg"))
            run.metrics = {"registry_version": v}
            runs.append(run.id)
    async with session_scope() as db:
        assert (await QuantumService(db).promote(users["alice"], runs[0]))["promote"] is True
    async with session_scope() as db:
        d = await QuantumService(db).promote(users["alice"], runs[1])
    assert d["promote"] is False and d["per_task"]["herg"]["relative_gain"] < 0 and reg.production_version("hqnn")
    async with session_scope() as db:
        d2 = await QuantumService(db).promote(users["alice"], runs[1], override=True)
    assert d2["promote"] and "override" in d2["reason"]
    async with session_scope() as db:
        with pytest.raises(Conflict):
            r, _ = await QuantumService(db).start(users["alice"], pid, LabConfig("herg"))
            await db.flush()
            await QuantumService(db).promote(users["alice"], r.id)  # no trained model yet
        with pytest.raises(NotFound):
            await QuantumService(db).promote(users["eve"], runs[0])


async def _status(jid):
    async with session_scope() as db:
        return (await db.execute(select(Job.status).where(Job.id == jid))).scalar_one()


# ---------------- generation ----------------
def test_validation_gate_rejects_each_kind_of_bad_structure_with_its_own_reason():
    from app.generation.validation import check

    seen: set[str] = set()
    assert check("CCCCCO", seen).reason is None and check("OCCCCC", seen).reason == "duplicate"
    for smi, why in (("not_smiles", "unparseable"), ("CC", "size"), ("C" * 80, "size"), ("CCCC.CCCC", "fragmented"), ("CCCCC(=S)OC", "unwanted_substructure"), ("CCCC(=O)[SH]", "unwanted_substructure"),
                     ("CCCCCOOCCCCC", "unwanted_substructure")):  # fmt: skip
        assert check(smi, set()).reason == why, smi


def test_mutations_produce_valid_distinct_molecules_deterministically():
    from rdkit import Chem

    from app.generation import generator as g

    out = g.GraphGA().generate(["CC(=O)Oc1ccccc1C(=O)O", "CCN(CC)CCNC(=O)c1ccc(N)cc1"], 40, random.Random(7))
    assert out and all(Chem.MolFromSmiles(s) is not None for s in out)
    assert out == g.GraphGA().generate(["CC(=O)Oc1ccccc1C(=O)O", "CCN(CC)CCNC(=O)c1ccc(N)cc1"], 40, random.Random(7))
    assert g.GraphGA().generate([], 5, random.Random(0)) == [] and g.mutate("not-smiles", random.Random(0)) is None


def test_loop_reports_the_funnel_each_round_hard_rejects_and_soft_scores_with_breakdown():
    from rdkit import Chem

    from app.chem import constraints as c
    from app.chem import descriptors
    from app.generation.loop import LoopSettings, run_loop

    rules = [c.Rule("mol_weight", "hard", "lt", value_max=300.0), c.Rule("logp", "soft", "lt", value_max=1.5, weight=2.0)]

    def scorer(smis):
        return [{"values": descriptors.compute(Chem.MolFromSmiles(s))["values"], "confidence": 0.9, "in_domain": True} for s in smis]

    rounds = []
    res = run_loop(rules, scorer, LoopSettings(count=40, rounds=3, keep=8, seed=2), seed_smiles=["CC(=O)Oc1ccccc1C(=O)O"], on_round=rounds.append)
    assert [r["round"] for r in rounds] == [1, 2, 3][: len(rounds)] and all(set(r) == {"round", "generated", "valid", "passed_hard", "scored", "best_score"} for r in rounds)
    assert all(r["generated"] >= r["valid"] >= r["passed_hard"] >= r["scored"] for r in rounds)  # the funnel only narrows
    keys = [x.inchikey for x in res.candidates]
    assert len(keys) == len(set(keys)) and res.candidates[0].passed_hard
    top = res.candidates[0]
    assert {b["property"] for b in top.breakdown} == {"mol_weight", "logp"} and top.values["mol_weight"] < 300
    assert all(not x.passed_hard for x in res.candidates if x.values["mol_weight"] >= 300)
    assert [x.passed_hard for x in res.candidates] == sorted((x.passed_hard for x in res.candidates), reverse=True)  # hard-pass first


def test_low_confidence_candidates_rank_below_equally_scored_confident_ones():
    from app.chem import constraints as c
    from app.generation.loop import adjusted

    ev = c.evaluate([c.Rule("x", "soft", "lt", value_max=1.0)], {"x": 0.0})
    assert adjusted(ev, 0.95, True) > adjusted(ev, 0.2, True) > adjusted(ev, 0.95, False) * 0.0  # confident > unsure
    assert adjusted(ev, 0.95, True) > adjusted(ev, 0.95, False)  # in-domain beats out-of-domain at equal score


def test_loop_stops_on_cancel_and_on_convergence():
    from app.chem import constraints as c
    from app.generation.loop import LoopSettings, run_loop

    rules = [c.Rule("a", "hard", "lt", value_max=10.0)]
    flat = lambda smis: [{"values": {"a": 1.0}, "confidence": 1.0, "in_domain": True} for _ in smis]  # noqa: E731
    res = run_loop(rules, flat, LoopSettings(count=20, rounds=10, patience=2, seed=1), seed_smiles=["CCCCCO"])
    assert res.stopped_because == "converged" and len(res.funnel) < 10
    assert run_loop(rules, flat, LoopSettings(count=20, rounds=5), seed_smiles=["CCCCCO"], should_cancel=lambda: True).stopped_because == "cancelled"


async def test_generation_service_validates_and_handoff_flips_failed_rules(users):
    from app.chem import constraints as c
    from app.services.constraints import ConstraintService
    from app.services.generation import GenerationRequest, GenerationService

    pid = await proj(users)
    async with session_scope() as db:
        cs = await ConstraintService(db).create(users["alice"], pid, None, [c.Rule("mol_weight", "hard", "lt", value_max=500.0), c.Rule("logp", "soft", "lt", value_max=3.0)])
        csid = cs.id
    async with session_scope() as db:
        svc = GenerationService(db)
        for bad in (GenerationRequest(pid, csid, "scaffold"), GenerationRequest(pid, csid, "scaffold", scaffold_smiles="not smiles"), GenerationRequest(pid, csid, "seed"), GenerationRequest(pid, csid, "seed", seed_smiles="CCO", count=0), GenerationRequest(pid, csid, "bogus")):
            with pytest.raises(Invalid):
                await svc.start(users["alice"], bad)
        scaffold_run, _ = await svc.start(users["alice"], GenerationRequest(pid, csid, "scaffold", scaffold_smiles="c1ccccc1", count=10, rounds=2))
        assert scaffold_run.start_mode == "scaffold" and scaffold_run.settings["scaffold_smiles"] == "c1ccccc1"
        run, job = await svc.start(users["alice"], GenerationRequest(pid, csid, "seed", seed_smiles="CCO", count=10, rounds=2), idempotency_key="k")
        run2, job2 = await svc.start(users["alice"], GenerationRequest(pid, csid, "seed", seed_smiles="CCO", count=10, rounds=2), idempotency_key="k")
        assert job.id == job2.id and run.id == run2.id and job.queue == "cpu"
        with pytest.raises(NotFound):
            await GenerationService(db).results(users["eve"], run.id)
        req = await svc.seed_from_failed(users["alice"], pid, run.seed_molecule_id, csid, {"mol_weight": 612.0, "logp": 5.7})
        flipped = await ConstraintService(db).rules_of(req.constraint_set_id)
        assert {r.property_key for r in flipped} == {"mol_weight", "logp"} and req.mode == "seed"
        with pytest.raises(Invalid, match="nothing to optimise"):
            await svc.seed_from_failed(users["alice"], pid, run.seed_molecule_id, csid, {"mol_weight": 100.0, "logp": 1.0})


def test_scaffold_generator_never_returns_a_molecule_without_the_requested_core():
    import random

    from rdkit import Chem

    from app.generation.generator import ScaffoldGA

    core = Chem.MolFromSmiles("c1ccccc1")
    generator = ScaffoldGA("c1ccccc1")
    candidates = generator.generate(["c1ccccc1O", "c1ccccc1N"], 40, random.Random(17))
    assert candidates
    assert all(Chem.MolFromSmiles(s).HasSubstructMatch(core) for s in candidates)


async def test_generation_job_end_to_end_with_a_fake_scorer(users, monkeypatch):
    from rdkit import Chem

    from app.chem import constraints as c
    from app.chem import descriptors
    from app.clients.queue import get_queue
    from app.jobs import handlers
    from app.jobs import handlers as H

    H.register_all()
    from app.jobs.handlers import generation as G
    from app.jobs.runner import JobRunner
    from app.models.core import MoleculeLineage
    from app.models.jobs import GenerationCandidate
    from app.services.constraints import ConstraintService
    from app.services.generation import GenerationRequest, GenerationService

    def scorer(smis):
        return [{"values": descriptors.compute(Chem.MolFromSmiles(s))["values"], "confidence": 0.9, "in_domain": True} for s in smis]

    monkeypatch.setattr(G, "make_scorer", lambda engine=None: scorer)
    pid = await proj(users)
    async with session_scope() as db:
        cs = await ConstraintService(db).create(users["alice"], pid, None, [c.Rule("mol_weight", "hard", "lt", value_max=400.0), c.Rule("qed_exact", "soft", "gte", value_min=0.6)])
        run, job = await GenerationService(db).start(users["alice"], GenerationRequest(pid, cs.id, "seed", seed_smiles="CC(=O)Oc1ccccc1C(=O)O", count=25, rounds=2, keep=6))
        run_id, job_id = run.id, job.id
    msg = await get_queue().receive("cpu", 0, visibility=120)
    assert await JobRunner(get_queue(), "cpu").handle(msg) == "succeeded"
    async with session_scope() as db:
        j = (await db.execute(select(Job).where(Job.id == job_id))).scalar_one()
        res = await GenerationService(db).results(users["alice"], run_id)
        cands = (await db.execute(select(GenerationCandidate).where(GenerationCandidate.run_id == run_id))).scalars().all()
        lineage = (await db.execute(select(MoleculeLineage))).scalars().all()
    assert j.status == "succeeded" and j.result["funnel"] and j.result["n_candidates"] == len(cands) > 0
    assert res["funnel"] and res["candidates"][0]["passed_hard"] and all("label" in x for x in res["candidates"]) and lineage and all(x.produced_by_kind == "generation" for x in lineage)
    assert all(x.novelty is not None for x in cands)
    _ = H


# ---------------- docking (pure preparation) ----------------
PDB = """\
ATOM      1  N   ALA A   1      11.104  13.207   5.000  1.00 20.00           N
ATOM      2  CA  ALA A   1      12.000  13.000   5.500  1.00 20.00           C
ATOM      3  C   ALA A   1      13.000  12.000   5.000  1.00 20.00           C
ATOM      4  CA  GLY A   2      20.000  20.000  20.000  1.00 20.00           C
HETATM    5  O   HOH A 301      12.000  12.000  12.000  1.00 20.00           O
HETATM    6  NA   NA A 302       0.000   0.000   0.000  1.00 20.00          NA
HETATM    7  C1  LIG A 400      10.000  10.000  10.000  1.00 20.00           C
HETATM    8  C2  LIG A 400      11.000  10.000  10.000  1.00 20.00           C
HETATM    9  C3  LIG A 400      12.000  10.000  10.000  1.00 20.00           C
HETATM   10  C4  LIG A 400      13.000  10.000  10.000  1.00 20.00           C
HETATM   11  N1  LIG A 400      14.000  10.000  10.000  1.00 20.00           N
HETATM   12  O1  LIG A 400      15.000  10.000  10.000  1.00 20.00           O
END
"""


def test_binding_box_comes_from_the_cocrystal_ligand_and_never_from_water_or_ions():
    from app.docking import prep

    lig = prep.cocrystal_ligands(prep.parse_pdb(PDB))
    assert list(lig) == [("LIG", "A", 400)]  # water and sodium are not ligands
    box = prep.find_box(PDB)
    assert box["center"] == [12.5, 10.0, 10.0] and box["source"] == "cocrystal_ligand" and all(14 <= v <= prep.MAX_BOX for v in box["size"])
    assert prep.find_box(PDB, {"center": [1, 2, 3], "size": [10, 10, 10]})["source"] == "user"
    for bad in ({"center": [1, 2], "size": [1, 1, 1]}, {"center": [1, 2, 3], "size": [0, 1, 1]}, {"center": [1, 2, 3], "size": [99, 1, 1]}):
        with pytest.raises(ValueError):
            prep.find_box(PDB, bad)
    with pytest.raises(ValueError, match="no co-crystallised ligand"):
        prep.find_box("ATOM      1  N   ALA A   1      11.104  13.207   5.000  1.00 20.00           N\n")


def test_receptor_is_cleaned_to_protein_only_and_contacts_are_found():
    from app.docking import prep

    clean = prep.clean_receptor(PDB)
    assert "HOH" not in clean and "LIG" not in clean and " NA " not in clean and clean.count("ATOM") == 4 and clean.strip().endswith("END")
    assert "GLY" not in prep.clean_receptor(PDB, chain="B")
    ct = prep.contacts(np.array([[12.0, 12.0, 5.5]]), prep.parse_pdb(PDB), cutoff=4.0)
    assert ct[0]["residue"] == "ALA1" and ct[0]["distance"] <= 1.1 and all(c["residue"] != "GLY2" for c in ct) and prep.contacts(np.empty((0, 3)), prep.parse_pdb(PDB)) == []


def test_pocket_pdb_keeps_whole_nearby_residues_and_drops_waters_and_far_atoms():
    from app.docking import prep

    near = prep.pocket_pdb(PDB, [12.0, 12.0, 5.5], radius=3.0)
    assert "ALA" in near and near.endswith("END" + chr(10)) and "HOH" not in near
    assert prep.pocket_pdb(PDB, [500.0, 500.0, 500.0], radius=3.0) == ""  # nothing near: nothing to draw
    everything = prep.pocket_pdb(PDB, [12.0, 12.0, 5.5], radius=1000.0)
    assert len(everything) >= len(near) and all(ln.startswith("ATOM  ") for ln in everything.splitlines() if ln and ln != "END")


def test_pdb_ids_are_validated_and_docking_without_vina_fails_clearly():
    from app.clients.rcsb import valid_pdb_id
    from app.docking import vina

    assert valid_pdb_id("1abc") == "1ABC"
    for bad in ("abcd", "12", "1abc2", "../etc"):
        with pytest.raises(Invalid):
            valid_pdb_id(bad)
    try:
        import vina as _v  # noqa: F401
    except ImportError:
        with pytest.raises(vina.DockingError, match="vina"):
            vina.dock("CCO", PDB, {"center": [0, 0, 0], "size": [20, 20, 20]})


async def test_docking_service_validates_target_pdb_and_box(users):
    from app.services.docking import DockingService
    from app.services.molecules import MoleculeService

    pid = await proj(users)
    async with session_scope() as db:
        mid = (await MoleculeService(db).get_or_create("CCO")).id
        s = DockingService(db)
        for kw in (dict(pdb_id="zzz"), dict(), dict(pdb_id="1ABC", exhaustiveness=99), dict(pdb_id="1ABC", box={"center": [1], "size": [1, 1, 1]})):
            with pytest.raises(Invalid):
                await s.start(users["alice"], pid, mid, **kw)
        run, job = await s.start(users["alice"], pid, mid, pdb_id="1abc")
        assert job.queue == "heavy" and job.payload["pdb_id"] == "1ABC"
        j2 = await s.start_many(users["alice"], pid, [mid], pdb_id="1ABC")
        assert j2.payload["n_ligands"] == 1
        with pytest.raises(NotFound):
            await s.start(users["eve"], pid, mid, pdb_id="1ABC")


# ---------------- render ----------------
def test_render_commands_batches_and_scene():
    from app.render import pipeline, scene

    s = pipeline.RenderSettings(resolution=512, samples=16, frames=48, gpu=False)
    c = pipeline.blender_command("blender", Path("s.json"), Path("o"), s, start=1, end=24)
    assert c[:3] == ["blender", "-b", "-noaudio"] and "--gpu" not in c and c[c.index("--end") + 1] == "24" and "--still" in pipeline.blender_command("b", Path("s"), Path("o"), s, still=True)
    assert "--gpu" in pipeline.blender_command("b", Path("s"), Path("o"), pipeline.RenderSettings())
    assert pipeline.ffmpeg_command(Path("f"), Path("o.mp4"))[-1] == "o.mp4" and "libx264" in pipeline.ffmpeg_command(Path("f"), Path("o.mp4"))
    assert pipeline.frame_batches(50, 24) == [(1, 24), (25, 48), (49, 50)] and pipeline.frame_batches(10, 4, {1, 2, 3, 7}) == [(4, 6), (8, 10)] and pipeline.frame_batches(3, 24, {1, 2, 3}) == []
    sc = scene.from_smiles("CC(=O)Oc1ccccc1C(=O)O")
    assert len(sc.atoms) == 21 and sc.radius > 3 and json.loads(sc.to_json())["atoms"][0]["element"] and {a.element for a in sc.atoms} == {"C", "O", "H"}
    assert any(b[2] == 3 for b in sc.bonds)  # aromatic bonds are flagged
    with pytest.raises(pipeline.RenderError):
        pipeline.run([sys.executable, "-c", "import sys; sys.exit(3)"], 10)


def test_blender_script_is_valid_python():
    import ast

    ast.parse((Path(__file__).parents[1] / "app" / "render" / "blender_scene.py").read_text())


def test_a_real_blender_render_produces_a_still_and_distinct_turntable_frames(tmp_path):
    from app.render import pipeline, scene

    blender = shutil.which("blender")
    if not blender:
        pytest.skip("Blender is installed only in the heavy/Phase-1 runtime image")
    (tmp_path / "scene.json").write_text(scene.from_smiles("c1ccccc1O").to_json())
    out = tmp_path / "out"
    out.mkdir()
    settings = pipeline.RenderSettings(resolution=128, samples=4, frames=4, gpu=False)
    commands = (
        pipeline.blender_command(blender, tmp_path / "scene.json", out, settings, still=True),
        pipeline.blender_command(blender, tmp_path / "scene.json", out, settings, start=1, end=2),
        pipeline.blender_command(blender, tmp_path / "scene.json", out, settings, start=3, end=4),
    )
    for command in commands:  # two frame batches, like the checkpointed worker
        r = subprocess.run(command, capture_output=True, text=True, timeout=300)
        assert r.returncode == 0, r.stderr[-400:]
    import hashlib

    assert (out / "still.png").stat().st_size > 1000
    frames = sorted(out.glob("frame_*.png"))
    assert len(frames) == 4 and len({hashlib.md5(f.read_bytes()).hexdigest() for f in frames}) == 4


# ---------------- literature ----------------
XML = """<?xml version="1.0"?><PubmedArticleSet>
<PubmedArticle><MedlineCitation><PMID>111</PMID><Article><Journal><Title>J Med Chem</Title></Journal><ArticleTitle>BACE1 inhibitors for Alzheimer's</ArticleTitle>
<Abstract><AbstractText Label="BACKGROUND">BACE1 inhibitors reduce amyloid beta.</AbstractText><AbstractText>Potency reached 5 nM.</AbstractText></Abstract></Article>
<DateCompleted><Year>2020</Year></DateCompleted></MedlineCitation><PubmedData><ArticleIdList><ArticleId IdType="doi">10.1/abc</ArticleId></ArticleIdList></PubmedData></PubmedArticle>
<PubmedArticle><MedlineCitation><PMID>222</PMID><Article><Journal><Title>Tox Sci</Title></Journal><ArticleTitle>hERG liability and cardiotoxicity</ArticleTitle>
<Abstract><AbstractText>Blockade of hERG channels prolongs the QT interval.</AbstractText></Abstract></Article></MedlineCitation></PubmedArticle>
<PubmedArticle><MedlineCitation><PMID>333</PMID><Article><ArticleTitle>No abstract here</ArticleTitle></Article></MedlineCitation></PubmedArticle>
</PubmedArticleSet>"""


def test_pubmed_xml_parsing_skips_articles_without_abstracts():
    from app.services.literature import parse_pubmed_xml

    papers = parse_pubmed_xml(XML)
    assert [p.pmid for p in papers] == ["111", "222"] and papers[0].doi == "10.1/abc" and "5 nM" in papers[0].abstract and papers[0].journal == "J Med Chem"


def test_chunking_overlaps_and_never_emits_empty_chunks():
    from app.services.literature import chunk_text

    assert chunk_text("") == [] and chunk_text("Short text.") == ["Short text."]
    chunks = chunk_text("A sentence about binding. " * 200, size=300, overlap=40)
    assert all(0 < len(c) <= 400 for c in chunks) and len(chunks) > 5


async def test_ingest_is_idempotent_and_search_ranks_by_similarity_with_citations(users):
    from app.services.literature import LiteratureService, parse_pubmed_xml

    papers = parse_pubmed_xml(XML)
    async with session_scope() as db:
        svc = LiteratureService(db)
        assert await svc.ingest(papers) == 2 and await svc.ingest(papers) == 0
    async with session_scope() as db:
        hits = await LiteratureService(db).search("hERG channel blockade and QT prolongation", k=2)
        assert hits[0]["citation"] == "PMID:222" and hits[0]["score"] > hits[1]["score"] and hits[0]["url"].endswith("/222/")
        assert (await LiteratureService(db).search("BACE1 potency", k=1))[0]["citation"] == "PMID:111"
        assert await LiteratureService(db).search("   ") == []


# ---------------- web search privacy + tools ----------------
@pytest.mark.parametrize("q,blocked", [("CC(=O)Oc1ccccc1C(=O)O toxicity", True), ("hERG of c1ccc2c(c1)CCN2C(=O)C", True), ("BACE-1 inhibitors review", False), ("mechanism of aspirin", False),
                                       ("see https://pubmed.ncbi.nlm.nih.gov/12345678/", False)])  # fmt: skip
def test_web_search_refuses_queries_that_contain_a_structure(q, blocked):
    from app.clients import search

    if blocked:
        with pytest.raises(Invalid):
            search.sanitise_query(q)
    else:
        assert search.sanitise_query(q)


async def test_agent_tools_return_errors_as_data_and_record_tool_results_for_the_guardrail(users):
    from app.agents.context import AppContext
    from app.agents.tool_impl import safe_call

    ctx = AppContext(users["alice"])
    bad = await safe_call(ctx, "similar_drugs", {"smiles": "not-smiles"})
    assert bad["error"] == "invalid" and "similar" not in bad.get("neighbours", [])
    web = await safe_call(ctx, "search_web", {"query": "CC(=O)Oc1ccccc1C(=O)O is toxic"})
    assert web["error"] == "invalid" and "structure" in web["message"]
    good = await safe_call(ctx, "similar_drugs", {"smiles": "CC(=O)Oc1ccccc1C(=O)O", "k": 2})
    assert good["neighbours"][0]["name"] == "acetylsalicylic acid" and len(ctx.tool_results) == 3
    cmp_ = await safe_call(ctx, "compare_molecules", {"smiles": ["CCO", "CCN"], "reference": "CC(=O)O"})
    assert set(cmp_["molecules"]) == {"CCO", "CCN", "CC(=O)O"} and "qed_exact" in cmp_["molecules"]["CCO"]
    assert (await safe_call(ctx, "compare_molecules", {"smiles": []}))["error"] == "invalid"
    assert (await safe_call(ctx, "predict_properties", {"nope": 1}))["error"] == "bad_arguments"


async def test_empty_literature_index_says_so_and_leaves_the_next_source_to_the_model(users, monkeypatch):
    from app.agents.context import AppContext
    from app.agents.tool_impl import safe_call
    from app.clients import search

    async def no_web(*a, **k):
        raise AssertionError("search_literature must not call the web on its own")

    monkeypatch.setattr(search, "search", no_web)
    ctx = AppContext(users["alice"])
    res = await safe_call(ctx, "search_literature", {"query": "hERG liability in CNS drugs"})
    assert res["results"] == [] and res["source"] == "literature_index" and "pubmed_search" in res["note"]
    assert ctx.citations == [] and ctx.tool_log[-1]["result"] == "no matches"


# ---------------- report ----------------
def test_pdf_report_renders_and_escapes_markup():
    from app.services.reports import render_pdf

    pdf = render_pdf({"title": "Report <b>& co", "narrative": "n", "plan_as_run": [{"step": 1, "tool": "t", "summary": "<script>", "status": "done", "est_cents": 1, "actual_cents": 1}],
                      "findings": [{"step": 1, "tool": "t", "summary": "s", "facts": {"n": 3}, "model_version": "v1"}], "citations": [{"title": "T", "id": "PMID:1"}], "disclaimer": "d"})  # fmt: skip
    assert pdf.startswith(b"%PDF") and len(pdf) > 1500


async def test_predict_tool_never_returns_empty_when_the_model_guesses_a_wrong_property_key(users):
    from app.agents.context import AppContext
    from app.agents.tool_impl import safe_call

    ctx = AppContext(users["alice"])
    wrong = await safe_call(ctx, "predict_properties", {"smiles": ["CC(=O)Oc1ccccc1C(=O)O"], "properties": ["molecular_weight", "logP"]})
    m = wrong["molecules"][0]
    assert m["computed_exactly"]["mol_weight"] == pytest.approx(180.16, abs=0.01) and m["unknown_properties"] == ["logP", "molecular_weight"] and "mol_weight" in m["available_property_keys"]
    right = await safe_call(ctx, "predict_properties", {"smiles": ["CCO"], "properties": ["mol_weight"]})
    assert list(right["molecules"][0]["computed_exactly"]) == ["mol_weight"] and "unknown_properties" not in right["molecules"][0]
    mixed = await safe_call(ctx, "predict_properties", {"smiles": ["CCO"], "properties": ["mol_weight", "bogus"]})
    assert list(mixed["molecules"][0]["computed_exactly"]) == ["mol_weight"] and mixed["molecules"][0]["unknown_properties"] == ["bogus"]


async def test_training_fetches_the_prepared_dataset_from_storage_once(tmp_path):
    from app.clients.storage import LocalStorage
    from app.jobs.handlers.training import PREPARED_FILES, PREPARED_KEY_PREFIX, ensure_prepared

    store = LocalStorage(str(tmp_path / "bucket"), "secret")
    target = tmp_path / "prepared"
    with pytest.raises(Invalid, match="not installed"):  # nothing published yet: a plain message, not a crash
        await ensure_prepared(store, target)
    for name in PREPARED_FILES:
        await store.put(PREPARED_KEY_PREFIX + name, name.encode())
    await ensure_prepared(store, target)
    assert {p.name for p in target.iterdir()} == set(PREPARED_FILES)
    assert (target / "features.npz").read_bytes() == b"features.npz"
    await store.delete(PREPARED_KEY_PREFIX + "molecules.csv.gz")
    await ensure_prepared(store, target)  # already on disk: no second download, no error
