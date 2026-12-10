"""The 8-qubit variational circuit (docs/design/hqnn.md).

    inputs in [0, π]  →  feature map  →  L × (Rot per qubit + CNOT entangler)  →  ⟨Z⟩ per qubit

Feature maps: angle, zz, iqp, reupload (data re-uploading: inputs are re-encoded every layer).
Backends: noise-free simulator (adjoint gradients), noisy simulator (depolarising channel after
every layer, density-matrix), real hardware through Amazon Braket (parameter-shift)."""

from __future__ import annotations

import math
from dataclasses import asdict, dataclass

FEATURE_MAPS = ("angle", "zz", "iqp", "reupload")
ENTANGLEMENTS = ("ring", "linear", "none")
BACKENDS = ("simulator", "noisy_simulator", "real_hardware")
MAX_SIM_QUBITS = 12  # simulation cost doubles per qubit; the design fixes 8 and caps experiments


@dataclass(frozen=True, slots=True)
class CircuitConfig:
    feature_map: str = "angle"
    n_qubits: int = 8
    n_layers: int = 2
    entanglement: str = "ring"
    backend: str = "simulator"
    noise_p: float = 0.0  # depolarising probability per qubit per layer (noisy_simulator)
    shots: int | None = None  # None = exact expectation values
    device_arn: str | None = None  # Braket device for real_hardware
    diff_method: str | None = None  # None = auto (see diff_method_for); "adjoint" to force it

    def __post_init__(self) -> None:
        if self.feature_map not in FEATURE_MAPS:
            raise ValueError(f"feature_map must be one of {FEATURE_MAPS}")
        if self.entanglement not in ENTANGLEMENTS:
            raise ValueError(f"entanglement must be one of {ENTANGLEMENTS}")
        if self.backend not in BACKENDS:
            raise ValueError(f"backend must be one of {BACKENDS}")
        if not 1 <= self.n_qubits <= MAX_SIM_QUBITS:
            raise ValueError(f"n_qubits must be in [1, {MAX_SIM_QUBITS}]")
        if self.n_layers < 1:
            raise ValueError("n_layers must be >= 1")
        if not 0.0 <= self.noise_p <= 1.0:
            raise ValueError("noise_p must be in [0, 1]")
        if self.backend == "real_hardware" and not self.device_arn:
            raise ValueError("real_hardware needs a device_arn")
        if self.backend == "noisy_simulator" and self.noise_p == 0.0:
            object.__setattr__(self, "noise_p", 0.01)

    @property
    def n_params(self) -> int:
        """Trainable circuit parameters: three rotation angles per qubit per layer."""
        return self.n_layers * self.n_qubits * 3

    def to_dict(self) -> dict:
        return asdict(self)


def entangling_pairs(n: int, kind: str) -> list[tuple[int, int]]:
    if kind == "none" or n < 2:
        return []
    pairs = [(i, i + 1) for i in range(n - 1)]
    if kind == "ring" and n > 2:
        pairs.append((n - 1, 0))
    return pairs


def circuit_stats(cfg: CircuitConfig) -> dict[str, int]:
    """Gate count and depth without building a device — the Quantum Lab's parameter-efficiency
    numbers. Counted from the same gate recipe `build_qnode` applies."""
    n, L = cfg.n_qubits, cfg.n_layers
    pairs = len(entangling_pairs(n, cfg.entanglement))
    fm_gates = {"angle": n, "zz": 2 * n + 3 * n, "iqp": 3 * n + 3 * n, "reupload": n}[cfg.feature_map]
    enc_reps = L if cfg.feature_map == "reupload" else 1
    gates = enc_reps * fm_gates + L * (n + pairs)
    # Depth of a layer: one rotation, then entanglers (ring entanglers cannot all run in parallel).
    depth = enc_reps * (3 if cfg.feature_map in ("zz", "iqp") else 1) + L * (1 + (2 if pairs else 0))
    return {"params": cfg.n_params, "gates": gates, "depth": depth, "qubits": n}


def _apply_feature_map(qml, cfg: CircuitConfig, x) -> None:
    wires = list(range(cfg.n_qubits))
    fm = cfg.feature_map
    if fm in ("angle", "reupload"):
        qml.AngleEmbedding(x, wires=wires, rotation="X")
    elif fm == "iqp":
        qml.IQPEmbedding(x, wires=wires, n_repeats=1)
    elif fm == "zz":
        for w in wires:
            qml.Hadamard(wires=w)
            qml.RZ(2.0 * x[..., w], wires=w)
        for a, b in entangling_pairs(cfg.n_qubits, "ring"):
            qml.CNOT(wires=[a, b])
            qml.RZ(2.0 * (math.pi - x[..., a]) * (math.pi - x[..., b]), wires=b)
            qml.CNOT(wires=[a, b])


def build_device(cfg: CircuitConfig):
    import pennylane as qml

    n = cfg.n_qubits
    if cfg.backend == "simulator":
        return qml.device("default.qubit", wires=n, shots=cfg.shots)
    if cfg.backend == "noisy_simulator":
        return qml.device("default.mixed", wires=n, shots=cfg.shots)
    try:
        return qml.device(
            "braket.aws.qubit", device_arn=cfg.device_arn, wires=n, shots=cfg.shots or 100
        )
    except Exception as exc:  # plugin missing or no AWS credentials
        raise RuntimeError(f"cannot open Braket device {cfg.device_arn}: {exc}") from exc


def diff_method_for(cfg: CircuitConfig) -> str:
    """Exact-statevector simulation uses backprop: it gives the same gradients as adjoint
    (verified to ~1e-8) but PennyLane's adjoint cannot broadcast a batch, so it re-runs one
    circuit per sample and is ~100x slower on a minibatch. Adjoint stays selectable."""
    if cfg.diff_method:
        return cfg.diff_method
    if cfg.backend == "simulator":
        return "backprop" if cfg.shots is None else "parameter-shift"
    if cfg.backend == "noisy_simulator":
        return "backprop"
    return "parameter-shift"  # hardware cannot run adjoint (hqnn.md)


def build_qnode(cfg: CircuitConfig, diff_method: str | None = None):
    """Return `f(inputs[B, n], weights[L, n, 3]) -> tensor[B, n]` of ⟨Z⟩ values in [-1, 1]."""
    import pennylane as qml
    import torch

    dev = build_device(cfg)
    method = diff_method or diff_method_for(cfg)
    pairs = entangling_pairs(cfg.n_qubits, cfg.entanglement)

    @qml.qnode(dev, interface="torch", diff_method=method)
    def circuit(inputs, weights):
        if cfg.feature_map != "reupload":
            _apply_feature_map(qml, cfg, inputs)
        for layer in range(cfg.n_layers):
            if cfg.feature_map == "reupload":
                _apply_feature_map(qml, cfg, inputs)
            for w in range(cfg.n_qubits):
                qml.Rot(weights[layer, w, 0], weights[layer, w, 1], weights[layer, w, 2], wires=w)
            for a, b in pairs:
                qml.CNOT(wires=[a, b])
            if cfg.backend == "noisy_simulator" and cfg.noise_p > 0:
                for w in range(cfg.n_qubits):
                    qml.DepolarizingChannel(cfg.noise_p, wires=w)
        return [qml.expval(qml.PauliZ(w)) for w in range(cfg.n_qubits)]

    def run(inputs, weights):
        out = circuit(inputs, weights)
        return torch.stack(list(out), dim=-1).to(inputs.dtype)

    return run


def draw_circuit_svg(cfg: CircuitConfig) -> str:
    """Read-only circuit preview for the Quantum Lab (a diagram, not an editor). Pure Python so
    the API can render it without PennyLane or a simulator."""
    n, L = cfg.n_qubits, cfg.n_layers
    cell, left, top = 56, 70, 30
    cols: list[list[tuple[str, tuple[int, ...]]]] = []

    def enc_cols(label: str) -> None:
        if label in ("angle", "reupload"):
            cols.append([("RX(x)", (w,)) for w in range(n)])
        elif label == "iqp":
            cols.append([("H", (w,)) for w in range(n)])
            cols.append([("RZ(x)", (w,)) for w in range(n)])
            cols.append([("ZZ(x·x)", (a, b)) for a, b in entangling_pairs(n, "linear")][::2])
            cols.append([("ZZ(x·x)", (a, b)) for a, b in entangling_pairs(n, "linear")][1::2])
        elif label == "zz":
            cols.append([("H", (w,)) for w in range(n)])
            cols.append([("RZ(2x)", (w,)) for w in range(n)])
            cols.append([("ZZ", (a, b)) for a, b in entangling_pairs(n, "linear")][::2])
            cols.append([("ZZ", (a, b)) for a, b in entangling_pairs(n, "linear")][1::2])
            if n > 2:
                cols.append([("ZZ", (n - 1, 0))])

    if cfg.feature_map != "reupload":
        enc_cols(cfg.feature_map)
    pairs = entangling_pairs(n, cfg.entanglement)
    for _ in range(L):
        if cfg.feature_map == "reupload":
            enc_cols("reupload")
        cols.append([("Rot", (w,)) for w in range(n)])
        for k, p in enumerate(pairs):
            cols.append([("●", p)])
    cols = [c for c in cols if c]
    width = left + cell * (len(cols) + 1)
    height = top * 2 + cell * n
    out = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
        'font-family="monospace" font-size="11">'
    ]
    for w in range(n):
        y = top + cell * w + cell // 2
        out.append(f'<text x="8" y="{y + 4}">q{w}</text>')
        out.append(f'<line x1="{left - 10}" y1="{y}" x2="{width - 20}" y2="{y}" stroke="#888"/>')
        out.append(f'<text x="{width - 18}" y="{y + 4}">⟨Z⟩</text>')
    for ci, col in enumerate(cols):
        x = left + cell * ci + cell // 2
        for label, wires in col:
            ys = [top + cell * w + cell // 2 for w in wires]
            if len(wires) > 1:
                out.append(
                    f'<line x1="{x}" y1="{min(ys)}" x2="{x}" y2="{max(ys)}" stroke="#333" stroke-width="2"/>'
                )
                for y in ys:
                    out.append(f'<circle cx="{x}" cy="{y}" r="4" fill="#333"/>')
            else:
                out.append(
                    f'<rect x="{x - 22}" y="{ys[0] - 12}" width="44" height="24" rx="4" '
                    'fill="#e8f0fe" stroke="#1a56db"/>'
                )
                out.append(f'<text x="{x}" y="{ys[0] + 4}" text-anchor="middle">{label}</text>')
    out.append("</svg>")
    return "".join(out)
