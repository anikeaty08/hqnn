import numpy as np
import pandas as pd
import pytest

pytest.importorskip("rdkit")
from app.ml import curation, features  # noqa: E402
from app.ml.tasks import Kind  # noqa: E402

FAST = curation.CurationConfig(canonical_tautomer=False)


def test_standardise_strips_salt_neutralises_and_keys():
    a = curation.standardise("CC(=O)[O-].[Na+]", FAST)  # sodium acetate
    b = curation.standardise("CC(=O)O", FAST)
    assert a.reason is None and a.inchikey == b.inchikey and a.smiles == b.smiles


def test_same_molecule_written_two_ways_has_one_key():
    assert curation.standardise("OCC", FAST).inchikey == curation.standardise("C(O)C", FAST).inchikey


@pytest.mark.parametrize(
    "smi,reason",
    [("", "empty_smiles"), ("not_a_smiles", "unparseable"), ("C", "too_small"), ("c1ccccc1[As](c1ccccc1)c1ccccc1", "non_organic_element")],
)
def test_rejections(smi, reason):
    assert curation.standardise(smi, FAST).reason == reason


def test_size_limits():
    big = "C" * 120
    assert curation.standardise(big, FAST).reason == "too_large"
    assert curation.standardise("CCCCCCCCCC", curation.CurationConfig(canonical_tautomer=False, max_mol_weight=50)).reason == "mol_weight_over_limit"


def test_tautomers_collapse_when_enabled():
    k1 = curation.standardise("Oc1ccccn1", curation.CurationConfig()).inchikey
    k2 = curation.standardise("O=c1cccc[nH]1", curation.CurationConfig()).inchikey
    assert k1 == k2


def test_resolve_labels_classification_majority_and_ties():
    r = curation.resolve_labels
    assert r(pd.Series([1, 1, 0]), Kind.CLASSIFICATION, None) == 1.0
    assert r(pd.Series([0, 0, 1]), Kind.CLASSIFICATION, None) == 0.0
    assert np.isnan(r(pd.Series([0, 1]), Kind.CLASSIFICATION, None))
    assert np.isnan(r(pd.Series([np.nan]), Kind.CLASSIFICATION, None))


def test_resolve_labels_regression_median_and_spread():
    r = curation.resolve_labels
    assert r(pd.Series([1.0, 1.2, 5.0]), Kind.REGRESSION, None) == 1.2
    assert r(pd.Series([1.0, 1.4]), Kind.REGRESSION, 1.0) == pytest.approx(1.2)
    assert np.isnan(r(pd.Series([1.0, 4.0]), Kind.REGRESSION, 1.0))


def test_curate_dedupes_counts_and_reports():
    raw = pd.DataFrame({
        "smiles": ["OCC", "C(O)C", "CC(=O)[O-].[Na+]", "CC(=O)O", "bad", "CCN", "c1ccccc1[As](c1ccccc1)c1ccccc1"],
        "herg": [1, 1, 0, 0, 1, np.nan, 1],
    })  # fmt: skip
    out, rep = curation.curate(raw, "t", None, FAST)
    assert len(out) == 2 and rep.rows_in == 7  # ethanol, acetic acid (ethylamine has no label)
    assert rep.dropped["unparseable"] == 1 and rep.dropped["non_organic_element"] == 1
    assert rep.dropped["no_label"] == 1 and rep.duplicate_groups == 2
    assert out["inchikey"].is_unique


def test_curate_drops_conflicting_labels():
    raw = pd.DataFrame({"smiles": ["OCC", "C(O)C"], "herg": [0, 1]})
    out, rep = curation.curate(raw, "t", None, FAST)
    assert out.empty and rep.conflicts_dropped["herg"] == 1


def test_merge_multitask_joins_on_inchikey_first_wins():
    a = pd.DataFrame({"inchikey": ["K1", "K2"], "smiles": ["a", "b"], "herg": [1.0, 0.0]})
    b = pd.DataFrame({"inchikey": ["K2", "K3"], "smiles": ["b", "c"], "herg": [1.0, 1.0], "ames": [1.0, 0.0]})
    m = curation.merge_multitask({"a": a, "b": b}).set_index("inchikey")
    assert set(m.index) == {"K1", "K2", "K3"}
    assert m.loc["K2", "herg"] == 0.0  # first dataset wins the conflict
    assert m.loc["K3", "herg"] == 1.0 and np.isnan(m.loc["K1", "ames"])


def test_featurise_shapes_and_bad_smiles():
    desc, fp, ok = features.featurise(["CCO", "c1ccccc1", "nope"])
    assert ok.tolist() == [True, True, False]
    assert desc.shape == (3, len(features.descriptor_names())) and 150 < desc.shape[1] < 300
    assert fp.shape == (3, 2048) and fp[0].sum() > 0 and fp[2].sum() == 0


def test_scaler_roundtrip_no_nans_and_train_only_statistics():
    desc, _, _ = features.featurise(["CCO", "c1ccccc1", "CC(=O)O", "CCN", "c1ccncc1", "CCCC"])
    sc = features.FeatureScaler.fit(desc[:4])
    z = sc.transform(desc)
    assert np.isfinite(z).all() and z.shape[1] == sc.n_features
    sc2 = features.FeatureScaler.from_dict(sc.to_dict())
    assert np.allclose(sc2.transform(desc), z, atol=1e-6)


def test_scaler_handles_inf_and_constant_columns():
    d = np.array([[1.0, 5.0, np.inf], [2.0, 5.0, 1.0], [3.0, 5.0, 2.0]], dtype=np.float32)
    sc = features.FeatureScaler.fit(d)
    assert sc.keep.tolist() == [True, False, True]
    assert np.isfinite(sc.transform(d)).all()


def test_max_tanimoto():
    fp = np.array([[1, 1, 0, 0], [0, 0, 1, 1]], dtype=np.uint8)
    q = np.array([[1, 1, 0, 0], [1, 0, 0, 0], [0, 0, 0, 0]], dtype=np.uint8)
    assert features.max_tanimoto(q, fp).tolist() == [1.0, 0.5, 0.0]
