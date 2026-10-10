import numpy as np
import pytest

torch = pytest.importorskip("torch")
pytest.importorskip("pennylane")
from app.ml.circuit import CircuitConfig  # noqa: E402
from app.ml.losses import MaskedMultiTaskLoss, TargetScaler, label_balanced_weights, pos_weights  # noqa: E402
from app.ml.model import ModelConfig  # noqa: E402
from app.ml.tasks import TASKS, Kind  # noqa: E402
from app.ml.train import TrainConfig, predict, train  # noqa: E402

CLS = next(i for i, t in enumerate(TASKS) if t.kind is Kind.CLASSIFICATION)
REG = next(i for i, t in enumerate(TASKS) if t.kind is Kind.REGRESSION)


def _data(n=120, d=12, seed=0):
    rng = np.random.default_rng(seed)
    x = rng.normal(size=(n, d)).astype(np.float32)
    y = np.full((n, len(TASKS)), np.nan, dtype=np.float32)
    y[:, CLS] = (x[:, 0] > 0).astype(np.float32)
    y[:, REG] = 3.0 + 2.0 * x[:, 1]
    return x, y


CFG = ModelConfig(in_features=12, circuit=CircuitConfig(n_qubits=4, n_layers=2), dropout=0.0)


def test_loss_ignores_nan_labels_and_is_zero_gradient_there():
    out = torch.zeros(2, len(TASKS), requires_grad=True)
    y = torch.full((2, len(TASKS)), float("nan"))
    y[0, CLS] = 1.0
    loss = MaskedMultiTaskLoss()(out, y)
    loss.backward()
    assert loss.item() == pytest.approx(np.log(2), abs=1e-5)
    g = out.grad.numpy().copy()
    g[0, CLS] = 0
    assert np.all(g == 0)


def test_loss_with_no_labels_is_zero_not_nan():
    loss = MaskedMultiTaskLoss()(torch.zeros(2, len(TASKS)), torch.full((2, len(TASKS)), float("nan")))
    assert loss.item() == 0.0


def test_target_scaler_roundtrip_and_ignores_classification():
    _, y = _data()
    sc = TargetScaler.fit(y)
    back = sc.inverse(sc.transform(y))
    assert np.allclose(np.nan_to_num(back), np.nan_to_num(y), atol=1e-4)
    assert sc.mean[CLS] == 0 and sc.std[CLS] == 1 and sc.mean[REG] == pytest.approx(3.0, abs=0.5)


def test_pos_weight_is_neg_over_pos_and_clipped():
    y = np.full((100, len(TASKS)), np.nan, dtype=np.float32)
    y[:, CLS] = [1] * 10 + [0] * 90
    assert pos_weights(y)[CLS] == pytest.approx(9.0)
    y[:, CLS] = [1] * 1 + [0] * 99
    assert pos_weights(y)[CLS] == 10.0 and pos_weights(y)[REG] == 1.0


def test_label_balanced_weights_favour_rare_tasks_by_inverse_sqrt_count():
    y = np.full((400, len(TASKS)), np.nan, dtype=np.float32)
    y[:, REG] = 1.0  # 400 labels
    y[:25, CLS] = 0.0  # 25 labels
    w = label_balanced_weights(y)
    assert w[CLS] / w[REG] == pytest.approx(4.0)  # sqrt(400 / 25)
    assert np.mean(w[[CLS, REG]]) == pytest.approx(1.0)
    assert all(w[j] == 0 for j in range(len(TASKS)) if j not in (CLS, REG))  # unlabelled tasks carry no weight


def test_task_weights_shift_the_loss_toward_the_weighted_task():
    out = torch.zeros(1, len(TASKS))
    y = torch.full((1, len(TASKS)), float("nan"))
    y[0, CLS], y[0, REG] = 1.0, 2.0  # bce = ln2, mse = 4
    tw = np.ones(len(TASKS), dtype=np.float32)
    tw[CLS] = 3.0
    loss = MaskedMultiTaskLoss(task_weights=tw)(out, y)
    assert loss.item() == pytest.approx((3 * np.log(2) + 4) / 4, abs=1e-5)


def test_inv_sqrt_weighting_trains_and_unknown_mode_is_rejected():
    x, y = _data()
    _, res = train(CFG, TrainConfig(epochs=3, batch_size=32, task_weighting="inv_sqrt"), x[:90], y[:90], x[90:], y[90:])
    assert np.isfinite(res.history[-1]["val_loss"])
    with pytest.raises(ValueError):
        train(CFG, TrainConfig(epochs=1, task_weighting="nope"), x[:90], y[:90], x[90:], y[90:])


def test_training_learns_and_reports_progress():
    x, y = _data()
    seen = []
    model, res = train(CFG, TrainConfig(epochs=40, batch_size=32, lr=1e-2, patience=40), x[:90], y[:90], x[90:], y[90:], on_progress=seen.append)
    assert [r["epoch"] for r in seen] == list(range(1, 41)) and set(seen[0]) == {"epoch", "total_epochs", "train_loss", "val_loss"}
    assert res.history[-1]["train_loss"] < res.history[0]["train_loss"]
    p = predict(model, x[90:], res.target_scaler)
    from app.ml import metrics

    assert metrics.roc_auc(y[90:, CLS], p[:, CLS]) > 0.85
    assert metrics.r2(y[90:, REG], p[:, REG]) > 0.5
    assert 0.0 <= p[:, CLS].min() and p[:, CLS].max() <= 1.0


def test_same_seed_is_reproducible_and_different_seed_differs():
    x, y = _data(60)
    run = lambda s: train(CFG, TrainConfig(epochs=3, batch_size=20, seed=s), x[:40], y[:40], x[40:], y[40:])[1].history  # noqa: E731
    a, b, c = run(1), run(1), run(2)
    assert a == b and a != c


def test_early_stopping_restores_best_weights():
    x, y = _data(60)
    _, res = train(CFG, TrainConfig(epochs=40, batch_size=20, lr=0.5, patience=2), x[:40], y[:40], x[40:], y[40:])
    assert res.stopped_early and res.best_epoch <= len(res.history)
    assert res.best_val_loss == min(h["val_loss"] for h in res.history[: res.best_epoch])


def test_cancel_stops_between_epochs():
    x, y = _data(60)
    calls = {"n": 0}

    def cancel():
        calls["n"] += 1
        return calls["n"] > 2

    _, res = train(CFG, TrainConfig(epochs=10, batch_size=20), x[:40], y[:40], x[40:], y[40:], should_cancel=cancel)
    assert len(res.history) == 2


def test_checkpoint_resume_matches_uninterrupted_run(tmp_path):
    x, y = _data(60)
    args = (x[:40], y[:40], x[40:], y[40:])
    ck = tmp_path / "m.pt"
    full = train(CFG, TrainConfig(epochs=6, batch_size=20, patience=99), *args)[1].history
    calls = {"n": 0}
    train(CFG, TrainConfig(epochs=6, batch_size=20, patience=99), *args, checkpoint_path=ck,
          should_cancel=lambda: (calls.__setitem__("n", calls["n"] + 1) or calls["n"] > 3))  # fmt: skip
    resumed = train(CFG, TrainConfig(epochs=6, batch_size=20, patience=99), *args, checkpoint_path=ck)[1].history
    assert len(resumed) == 6
    assert [h["train_loss"] for h in resumed] == pytest.approx([h["train_loss"] for h in full], rel=1e-5)


def test_non_finite_loss_raises():
    x, y = _data(40)
    x[0, 0] = np.inf  # a corrupt feature row poisons the batch; training must fail loudly, not carry NaNs
    with pytest.raises(FloatingPointError):
        train(CFG, TrainConfig(epochs=3, batch_size=40), x[:30], y[:30], x[30:], y[30:])


def test_plateau_schedule_halves_the_learning_rate_and_survives_a_resume(tmp_path):
    x, y = _data()
    rng = np.random.default_rng(1)
    y_noise = y.copy()
    y_noise[:, REG] = rng.normal(size=len(y))  # nothing to learn: validation cannot improve for long
    ck = tmp_path / "m.pt"
    cfg = TrainConfig(epochs=8, batch_size=32, lr=1e-2, patience=50, lr_schedule="plateau", weight_decay=1e-2)
    _, res = train(CFG, cfg, x[:90], y_noise[:90], x[90:], y_noise[90:], checkpoint_path=ck)
    lrs = [r["lr"] for r in res.history]
    assert lrs[0] == pytest.approx(1e-2) and min(lrs) < 1e-2  # it was halved at least once
    # resuming from the last checkpoint keeps the reduced learning rate, not the initial one
    from dataclasses import replace

    _, res2 = train(CFG, replace(cfg, epochs=9), x[:90], y_noise[:90], x[90:], y_noise[90:], checkpoint_path=ck)
    assert len(res2.history) == 9 and res2.history[-1]["lr"] <= lrs[-1]
    with pytest.raises(ValueError):
        train(CFG, replace(cfg, lr_schedule="cosine"), x[:90], y[:90], x[90:], y[90:])
