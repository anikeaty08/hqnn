import numpy as np
import pytest

from app.ml import splits


def _scaffolds(n=400, n_groups=60, seed=0):
    rng = np.random.default_rng(seed)
    sizes = rng.integers(1, 20, n_groups)
    return [f"S{g}" for g, k in enumerate(sizes) for _ in range(k)][:n]


def test_partition_is_complete_disjoint_and_leak_free():
    sc = _scaffolds()
    sp = splits.scaffold_split(sc, seed=1)
    allidx = np.concatenate([sp.train, sp.val, sp.test])
    assert sorted(allidx) == list(range(len(sc)))
    splits.assert_no_scaffold_leakage(sc, sp)


def test_fractions_are_roughly_respected():
    sc = _scaffolds(2000, 400)
    tr, va, te = splits.scaffold_split(sc, seed=0).sizes()
    n = len(sc)
    assert abs(tr / n - 0.8) < 0.05 and abs(va / n - 0.1) < 0.05 and abs(te / n - 0.1) < 0.06


def test_same_seed_same_split_different_seed_different_split():
    sc = _scaffolds()
    a, b, c = (splits.scaffold_split(sc, seed=s) for s in (5, 5, 6))
    assert np.array_equal(a.test, b.test)
    assert not np.array_equal(a.test, c.test)


def test_bad_fractions_rejected_and_empty_ok():
    with pytest.raises(ValueError):
        splits.scaffold_split(["a"], fractions=(0.5, 0.5, 0.5))
    assert splits.scaffold_split([]).sizes() == (0, 0, 0)


def test_leakage_detector_fires():
    sp = splits.Split(np.array([0, 1]), np.array([2]), np.array([3]))
    with pytest.raises(AssertionError):
        splits.assert_no_scaffold_leakage(["A", "B", "A", "C"], sp)


def test_murcko_scaffold_groups_share_core():
    pytest.importorskip("rdkit")
    assert splits.murcko_scaffold("c1ccccc1CC") == splits.murcko_scaffold("c1ccccc1O") == "c1ccccc1"
    assert splits.murcko_scaffold("CCO") == ""  # acyclic
    with pytest.raises(ValueError):
        splits.murcko_scaffold("not a smiles")


def test_subsample_train():
    tr = np.arange(100)
    assert len(splits.subsample_train(tr, 0.1, 0)) == 10
    assert np.array_equal(splits.subsample_train(tr, 1.0, 0), tr)
    assert set(splits.subsample_train(tr, 0.5, 0)) <= set(tr)
    with pytest.raises(ValueError):
        splits.subsample_train(tr, 0.0, 0)
