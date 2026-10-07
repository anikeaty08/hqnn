import json

import pandas as pd
import pytest

pytest.importorskip("rdkit")
from app.ml import curation, datasets, pipeline  # noqa: E402
from app.ml.tasks import TASK_KEYS  # noqa: E402


def _write_csv(cache, name, df):
    p = cache / "raw" / name
    p.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(p, index=False)


def test_load_raw_from_cache_maps_columns_and_versions(tmp_path):
    spec = datasets.REGISTRY["esol"]
    _write_csv(tmp_path, "delaney-processed.csv", pd.DataFrame({
        "smiles": ["CCO", "c1ccccc1"], "measured log solubility in mols per litre": [0.5, -1.6]}))  # fmt: skip
    raw = datasets.load_raw(spec, tmp_path)
    assert list(raw.frame.columns) == ["smiles", "solubility_logs"] and len(raw.version) == 64
    assert datasets.load_raw(spec, tmp_path).version == raw.version


def test_missing_column_and_nonbinary_labels_raise(tmp_path):
    _write_csv(tmp_path, "delaney-processed.csv", pd.DataFrame({"smiles": ["CCO"]}))
    with pytest.raises(datasets.DatasetError, match="missing"):
        datasets.load_raw(datasets.REGISTRY["esol"], tmp_path)
    _write_csv(tmp_path, "HIV.csv", pd.DataFrame({"smiles": ["CCO"], "HIV_active": [2]}))
    with pytest.raises(datasets.DatasetError, match="non-binary"):
        datasets.load_raw(datasets.REGISTRY["hiv"], tmp_path)


def test_computed_qed_needs_pool_and_matches_rdkit(tmp_path):
    from rdkit import Chem
    from rdkit.Chem import QED

    with pytest.raises(datasets.DatasetError):
        datasets.load_raw(datasets.REGISTRY["qed"], tmp_path)
    raw = datasets.load_raw(datasets.REGISTRY["qed"], tmp_path, pooled_smiles=["CCO", "CC(=O)Oc1ccccc1C(=O)O"])
    assert raw.frame.loc[1, "qed"] == pytest.approx(QED.qed(Chem.MolFromSmiles("CC(=O)Oc1ccccc1C(=O)O")))


def test_davis_conversion_to_pkd():
    out = datasets._davis_to_pkd(pd.DataFrame({"Y": [10.0, 1000.0]}))
    assert out["Y"].tolist() == pytest.approx([8.0, 6.0])


def test_end_to_end_build_from_cached_files(tmp_path):
    cache = tmp_path / "cache"
    _write_csv(cache, "delaney-processed.csv", pd.DataFrame({
        "smiles": ["CCO", "c1ccccc1", "CC(=O)O", "CCCC", "c1ccncc1", "CCN", "CCCCO", "c1ccccc1O"],
        "measured log solubility in mols per litre": [0.5, -1.6, 1.0, -2.0, 0.2, 0.8, -0.2, -0.7]}))  # fmt: skip
    prep = pipeline.build(["esol", "qed"], cache, tmp_path / "out", curation.CurationConfig(canonical_tautomer=False))
    assert set(TASK_KEYS) <= set(prep.table.columns) and len(prep.table) == 8
    assert prep.table["solubility_logs"].notna().all() and prep.table["qed"].notna().all()
    assert prep.manifest["labels_per_task"]["solubility_logs"] == 8
    again = pipeline.load_prepared(tmp_path / "out")
    assert again.table.shape == prep.table.shape and (again.desc.shape == prep.desc.shape)
    assert json.loads((tmp_path / "out" / "manifest.json").read_text())["content_sha256"] == prep.manifest["content_sha256"]


def test_skip_unavailable_vs_strict(tmp_path):
    with pytest.raises(datasets.DatasetError):
        pipeline.fetch_and_curate(["herg"], tmp_path)  # PyTDC absent / offline → loud failure
    curated, meta = pipeline.fetch_and_curate(["herg"], tmp_path, skip_unavailable=True)
    assert curated == {} and "skipped" in meta["herg"]


def test_task_split_only_uses_labelled_rows_and_is_leak_free(prepared):
    sp = pipeline.task_split(prepared, "bace_pic50", seed=2)
    labelled = set(prepared.table.index[prepared.table["bace_pic50"].notna()])
    assert set(sp.train) | set(sp.val) | set(sp.test) == labelled
    sc = prepared.table["scaffold"]
    assert not ({sc[i] for i in sp.train} & {sc[i] for i in sp.test})
