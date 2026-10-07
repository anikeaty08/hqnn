"""The five experiments of hqnn.md. Each is a *sweep*: one varied parameter, a range, a seed
count — the same shape the Quantum Lab's `experiment_sweeps` / `sweep_points` tables store, so the
platform and the notebooks produce identical results from identical definitions."""

from __future__ import annotations

import math
from collections.abc import Callable
from dataclasses import dataclass, replace

import numpy as np

from app.ml.benchmark import BenchmarkConfig, RunResult, run_single
from app.ml.circuit import FEATURE_MAPS, CircuitConfig
from app.ml.pipeline import Prepared

SWEEPABLE = ("feature_map", "qubits", "layers", "train_fraction", "noise_p", "backend")


@dataclass(frozen=True, slots=True)
class SweepSpec:
    varying_param: str
    values: tuple
    seeds: tuple[int, ...] = (0, 1, 2, 3, 4)
    models: tuple[str, ...] = ("hqnn", "classical_twin")

    def __post_init__(self) -> None:
        if self.varying_param not in SWEEPABLE:
            raise ValueError(f"cannot sweep {self.varying_param!r}; choose from {SWEEPABLE}")
        if not self.values:
            raise ValueError("a sweep needs at least one value")


# Defaults for the five experiments.
FEATURE_MAP_ABLATION = SweepSpec("feature_map", FEATURE_MAPS)
QUBITS = SweepSpec("qubits", (2, 4, 6, 8, 10))
DEPTH = SweepSpec("layers", (1, 2, 3, 4, 6))
SMALL_DATA = SweepSpec("train_fraction", (0.05, 0.10, 0.25, 0.50, 1.0))
NOISE = SweepSpec("noise_p", (0.0, 0.001, 0.005, 0.01, 0.05))


def apply_point(cfg: BenchmarkConfig, param: str, value) -> tuple[CircuitConfig, float | None]:
    """Resolve one sweep point to a circuit config and a training fraction."""
    c = cfg.circuit
    if param == "feature_map":
        return replace(c, feature_map=value), None
    if param == "qubits":
        return replace(c, n_qubits=int(value)), None
    if param == "layers":
        return replace(c, n_layers=int(value)), None
    if param == "train_fraction":
        return c, float(value)
    if param == "noise_p":
        v = float(value)
        return replace(c, backend="noisy_simulator" if v > 0 else "simulator", noise_p=v), None
    if param == "backend":
        return replace(c, backend=value), None
    raise ValueError(param)


def run_sweep(
    prepared: Prepared,
    property_name: str,
    task: str,
    spec: SweepSpec,
    cfg: BenchmarkConfig,
    on_result: Callable[[RunResult], None] | None = None,
    should_cancel: Callable[[], bool] | None = None,
) -> list[RunResult]:
    """One `RunResult` per (point, model, seed). Cancellation is checked between runs, matching
    the job runner's chunk boundary."""
    out: list[RunResult] = []
    for value in spec.values:
        circuit, frac = apply_point(cfg, spec.varying_param, value)
        for model in spec.models:
            for seed in spec.seeds:
                if should_cancel and should_cancel():
                    return out
                r = run_single(
                    prepared, property_name, task, model, seed, cfg, circuit=circuit,
                    train_fraction=frac, variant={spec.varying_param: value},
                )  # fmt: skip
                out.append(r)
                if on_result:
                    on_result(r)
    return out


def gradient_variance(
    n_qubits: int, layers: tuple[int, ...] = (1, 2, 4, 8, 16), n_inits: int = 40, seed: int = 0
) -> list[dict]:
    """Barren-plateau check: Var[∂C/∂θ] of a local cost ⟨Z₀⟩ over random initialisations, as a
    function of depth, averaged over all circuit parameters (a single parameter can be
    structurally insensitive: with a CNOT ring, qubit 0's first rotation cancels out of ⟨Z₀⟩ at
    depth 1). Exponentially vanishing variance means gradients vanish as depth grows."""
    import torch

    from app.ml.circuit import build_qnode

    rng = np.random.default_rng(seed)
    rows = []
    for L in layers:
        run = build_qnode(CircuitConfig(n_qubits=n_qubits, n_layers=L))
        grads = []
        for _ in range(n_inits):
            x = torch.tensor(rng.uniform(0, math.pi, (1, n_qubits)), dtype=torch.float32)
            w = torch.tensor(rng.uniform(0, 2 * math.pi, (L, n_qubits, 3)), dtype=torch.float32, requires_grad=True)
            run(x, w)[0, 0].backward()
            grads.append(w.grad.flatten().numpy())
        var = np.var(np.stack(grads), axis=0, ddof=1)  # variance across inits, per parameter
        rows.append({"layers": L, "qubits": n_qubits, "grad_variance": float(var.mean()), "n_inits": n_inits})
    return rows
