import numpy as np
import pytest

torch = pytest.importorskip("torch")
pytest.importorskip("pennylane")
from app.ml import circuit as circ  # noqa: E402
from app.ml.model import ModelConfig, build_model, classical_twin, match_hidden  # noqa: E402
from app.ml.tasks import TASKS  # noqa: E402


def test_config_validation():
    for bad in (
        dict(feature_map="nope"), dict(entanglement="star"), dict(backend="gpu"), dict(n_qubits=0),
        dict(n_qubits=40), dict(n_layers=0), dict(noise_p=2.0), dict(backend="real_hardware"),
    ):  # fmt: skip
        with pytest.raises(ValueError):
            circ.CircuitConfig(**bad)
    assert circ.CircuitConfig(backend="noisy_simulator").noise_p > 0  # a noisy sim must be noisy


def test_entangling_pairs():
    assert circ.entangling_pairs(4, "ring") == [(0, 1), (1, 2), (2, 3), (3, 0)]
    assert circ.entangling_pairs(4, "linear") == [(0, 1), (1, 2), (2, 3)]
    assert circ.entangling_pairs(4, "none") == [] and circ.entangling_pairs(1, "ring") == []


@pytest.mark.parametrize("fm", circ.FEATURE_MAPS)
def test_readout_in_range_and_gradients_flow(fm):
    run = circ.build_qnode(circ.CircuitConfig(feature_map=fm, n_qubits=4, n_layers=2))
    x = torch.rand(5, 4) * 3.14
    w = torch.randn(2, 4, 3, requires_grad=True)
    out = run(x, w)
    assert out.shape == (5, 4) and out.abs().max() <= 1.0 + 1e-5
    out.sum().backward()
    assert w.grad.abs().sum() > 0


def test_batch_rows_are_independent():
    run = circ.build_qnode(circ.CircuitConfig(n_qubits=4))
    x, w = torch.rand(6, 4), torch.randn(2, 4, 3)
    assert torch.allclose(run(x, w)[2], run(x[2:3], w)[0], atol=1e-6)


def test_adjoint_matches_backprop():
    cfg = circ.CircuitConfig(n_qubits=4)
    x, w = torch.rand(3, 4), torch.randn(2, 4, 3)
    a = circ.build_qnode(cfg, "adjoint")(x, w)
    b = circ.build_qnode(cfg, "backprop")(x, w)
    assert torch.allclose(a, b, atol=1e-5)


def test_noise_shrinks_expectations_toward_zero():
    x, w = torch.rand(8, 4), torch.randn(2, 4, 3)
    clean = circ.build_qnode(circ.CircuitConfig(n_qubits=4))(x, w).abs().mean()
    noisy = circ.build_qnode(circ.CircuitConfig(n_qubits=4, backend="noisy_simulator", noise_p=0.2))(x, w).abs().mean()
    assert noisy < clean


def test_circuit_stats_and_svg_preview():
    cfg = circ.CircuitConfig(n_qubits=4, n_layers=3)
    st = circ.circuit_stats(cfg)
    assert st["params"] == 36 == cfg.n_params and st["gates"] > 0 and st["depth"] > 0
    svg = circ.draw_circuit_svg(cfg)
    assert svg.startswith("<svg") and svg.count("⟨Z⟩") == 4 and "Rot" in svg
    assert circ.circuit_stats(circ.CircuitConfig(feature_map="reupload", n_layers=4))["gates"] > circ.circuit_stats(
        circ.CircuitConfig(feature_map="angle", n_layers=4))["gates"]  # fmt: skip


def test_model_outputs_47_and_param_accounting():
    m = build_model(ModelConfig(in_features=20, circuit=circ.CircuitConfig(n_qubits=4)))
    out = m(torch.randn(3, 20))
    assert out.shape == (3, len(TASKS))
    pc = m.param_counts()
    assert pc["core"] == 24 and pc["total"] == pc["encoder"] + pc["core"] + pc["trunk_and_heads"]


def test_classical_twin_differs_only_in_core():
    cfg = ModelConfig(in_features=20, circuit=circ.CircuitConfig(n_qubits=8, n_layers=3))
    q, c = build_model(cfg), build_model(classical_twin(cfg))
    pq, pc = q.param_counts(), c.param_counts()
    assert pq["encoder"] == pc["encoder"] and pq["trunk_and_heads"] == pc["trunk_and_heads"]
    assert abs(pq["core"] - pc["core"]) <= 2 * 8 + 1  # within one hidden unit of the circuit's count
    assert type(c.core).__name__ == "ClassicalCore" and c(torch.randn(2, 20)).shape == (2, 47)


@pytest.mark.parametrize("target,width", [(24, 4), (72, 8), (200, 8)])
def test_match_hidden_is_closest(target, width):
    h = match_hidden(target, width)
    params = lambda k: 2 * width * k + k + width  # noqa: E731
    assert all(abs(params(h) - target) <= abs(params(k) - target) for k in (max(1, h - 1), h + 1))


def test_config_roundtrip():
    cfg = ModelConfig(in_features=7, circuit=circ.CircuitConfig(feature_map="zz", n_layers=3))
    assert ModelConfig.from_dict(cfg.to_dict()) == cfg
    with pytest.raises(ValueError):
        build_model(ModelConfig(in_features=7, core="photonic"))


def test_state_dict_roundtrip_gives_identical_predictions():
    cfg = ModelConfig(in_features=10, circuit=circ.CircuitConfig(n_qubits=4), dropout=0.0)
    a, b = build_model(cfg), build_model(cfg)
    b.load_state_dict(a.state_dict())
    a.eval(), b.eval()  # noqa: B018
    x = torch.randn(4, 10)
    assert torch.allclose(a(x), b(x))
    assert not np.isnan(a(x).detach().numpy()).any()
