"""A QDrugNet v2 model folder (model.pt, endpoints.csv, train_fp.npz) is served by the same InferenceEngine as the
older format. The weights here are random; this checks loading, which endpoints are reported, and the output shape."""

import numpy as np
import pandas as pd
import pytest

torch = pytest.importorskip("torch")
pytest.importorskip("rdkit")

from app.ml import features  # noqa: E402
from app.ml.inference import InferenceEngine  # noqa: E402
from app.ml.qdrug.catalogue import catalogue  # noqa: E402
from app.ml.qdrug.net import NetConfig, QDrugNet  # noqa: E402

TRAIN = ["CCO", "c1ccccc1O", "CC(=O)Oc1ccccc1C(=O)O", "CCN(CC)CC", "c1ccncc1", "CC(C)Cc1ccc(cc1)C(C)C(=O)O", "CN1CCC[C@H]1c1cccnc1", "OCC1OC(O)C(O)C(O)C1O"]
ENDPOINTS = [  # key, kind, labels, held-out score
    ("bbb", "classification", 1700, 0.9),  # an original endpoint: always reported
    ("solubility_logs", "regression", 8000, 0.8),
    ("toxcast_atg_xtt_cytotoxicity_up", "classification", 2500, 0.9),  # extended endpoint, learned well: reported
    ("toxcast_atg_ahr_cis_dn", "classification", 2900, 0.52),  # extended endpoint, barely above chance: left out
    ("ames", "classification", 10, 0.9),  # too few training labels: left out
]


def card_json(version, status):
    import json

    return json.dumps({"name": "hqnn", "version": version, "status": status, "created_at": "20261127000000", "dataset_sha256": "x", "code_commit": "",
                       "n_members": 2, "seeds": [0, 1], "param_counts": {}, "task_label_counts": {}, "notes": ""})


def write_model(root, version="v2test"):
    desc, fp, _ = features.featurise(TRAIN)
    scaler = features.FeatureScaler.fit(desc)
    width = int(scaler.transform(desc).shape[1]) + features.MORGAN_BITS
    cfg = NetConfig(in_features=width, n_outputs=len(ENDPOINTS), core="none", width=16, blocks=1)
    members = []
    for seed in range(2):
        torch.manual_seed(seed)
        members.append({"state": QDrugNet(cfg).state_dict(), "mu": torch.zeros(len(ENDPOINTS)), "sd": torch.ones(len(ENDPOINTS))})
    d = root / "hqnn" / version
    d.mkdir(parents=True)
    torch.save({"meta": {"feature_set": "base", "descriptor_names": features.descriptor_names(), "core": "none", "split": "t"},
                "net_config": cfg.to_dict(), "scaler": scaler.to_dict(), "members": members}, d / "model.pt")
    pd.DataFrame([{"key": k, "kind": kind, "family": "x", "train_labels": n, "test_n": 50, "test_metric": "auroc", "test_score": s}
                  for k, kind, n, s in ENDPOINTS]).to_csv(d / "endpoints.csv", index=False)
    np.savez(d / "train_fp.npz", packed=np.packbits(fp.astype(np.uint8), axis=1))
    (d / "card.json").write_text(card_json(version, "production"))
    (root / "hqnn" / "PRODUCTION").write_text(version)
    return d


def test_the_engine_serves_a_v2_model(tmp_path):
    write_model(tmp_path)
    engine = InferenceEngine(tmp_path, "hqnn")
    out = engine.predict(["CCO", "not a molecule"])
    good, bad = out
    assert good.model_version == "v2test" and good.inchikey
    assert set(good.tasks) == {"bbb", "solubility_logs", "toxcast_atg_xtt_cytotoxicity_up"}  # weak and thinly-trained endpoints are not reported
    t = good.tasks["toxcast_atg_xtt_cytotoxicity_up"]
    assert 0.0 <= t.value <= 1.0 and t.kind == "classification" and t.test_score == pytest.approx(0.9) and t.confidence_label in {"low", "medium", "high"}
    assert good.tasks["solubility_logs"].kind == "regression"
    assert good.qed_check is None  # this toy model has no qed endpoint
    assert not bad.in_domain and bad.warnings and not bad.tasks


def test_the_catalogue_names_the_extended_endpoints():
    cat = catalogue()
    assert cat["bbb"].core and not cat["toxcast_atg_xtt_cytotoxicity_up"].core
    assert cat["toxcast_atg_xtt_cytotoxicity_up"].name and cat["toxcast_atg_xtt_cytotoxicity_up"].family == "toxicity"


def test_promoting_over_a_v2_model_needs_an_override(tmp_path):
    from app.ml.registry import Registry

    d = write_model(tmp_path, "v2test")
    other = tmp_path / "hqnn" / "v1new"
    other.mkdir()
    (other / "card.json").write_text(card_json("v1new", "candidate"))
    (other / "metrics.json").write_text('{"val": {}, "test": {}}')
    decision = Registry(tmp_path).promote("hqnn", "v1new")
    assert not decision.promote and "v2" in decision.reason
    assert d.exists()
