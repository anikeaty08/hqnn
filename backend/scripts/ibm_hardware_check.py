"""Run the trained HQNN circuit on real IBM quantum hardware and compare it with the simulator.

    python scripts/ibm_hardware_check.py --registry <dir> [--molecules 16] [--shots 4000] [--backend ibm|local]

The classical encoder runs on the CPU and produces each molecule's 8 circuit inputs; only the
quantum core (feature map + trained layers, measuring <Z> on every qubit) runs on the device. Its
expectation values then go through the trained trunk and heads, so the report shows both how far
the hardware's raw <Z> values drift from the exact simulation and how much that moves the final
predictions. One batched job: on IBM's free plan (10 QPU minutes a month) a 16-molecule, 4,000-shot
check uses a few seconds.

IBM credentials come from the environment, never the command line:
    IBM_QUANTUM_TOKEN      API key from quantum.cloud.ibm.com
    IBM_QUANTUM_INSTANCE   instance name or CRN (e.g. "open-instance")
    IBM_QUANTUM_BACKEND    optional device name; default: least busy operational device
`--backend local` swaps the device for a shot-noise simulator, to check this script end to end."""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
from dataclasses import replace
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import numpy as np  # noqa: E402
import torch  # noqa: E402

from app.ml import pipeline  # noqa: E402
from app.ml.circuit import entangling_pairs  # noqa: E402
from app.ml.fit import design_matrix, load_artifact  # noqa: E402
from app.ml.pipeline import global_split  # noqa: E402
from app.ml.registry import Registry  # noqa: E402
from app.ml.tasks import TASKS, Kind  # noqa: E402


def ibm_device(n_qubits: int, shots: int):
    import pennylane as qml
    from qiskit_ibm_runtime import QiskitRuntimeService

    token, instance = os.environ.get("IBM_QUANTUM_TOKEN"), os.environ.get("IBM_QUANTUM_INSTANCE")
    if not token:
        raise SystemExit("IBM_QUANTUM_TOKEN is not set (put it in backend/.env, never on the command line)")
    service = QiskitRuntimeService(channel="ibm_quantum_platform", token=token, instance=instance or None)
    name = os.environ.get("IBM_QUANTUM_BACKEND")
    backend = service.backend(name) if name else service.least_busy(operational=True, simulator=False, min_num_qubits=n_qubits)
    print(f"IBM backend: {backend.name} ({backend.num_qubits} qubits)", flush=True)
    return qml.device("qiskit.remote", wires=n_qubits, backend=backend, shots=shots), backend.name


def make_core(cfg, weights: torch.Tensor, dev):
    """The trained circuit on any PennyLane device (same gates as app.ml.circuit.build_qnode)."""
    import pennylane as qml

    from app.ml.circuit import _apply_feature_map

    pairs = entangling_pairs(cfg.n_qubits, cfg.entanglement)
    w = weights.detach().numpy()

    @qml.qnode(dev, diff_method=None)
    def circuit(inputs):
        if cfg.feature_map != "reupload":
            _apply_feature_map(qml, cfg, inputs)
        for layer in range(cfg.n_layers):
            if cfg.feature_map == "reupload":
                _apply_feature_map(qml, cfg, inputs)
            for q in range(cfg.n_qubits):
                qml.Rot(*w[layer, q], wires=q)
            for a, b in pairs:
                qml.CNOT(wires=[a, b])
        return [qml.expval(qml.PauliZ(q)) for q in range(cfg.n_qubits)]

    return circuit


def heads(member, z: np.ndarray) -> np.ndarray:
    with torch.no_grad():
        h = member.trunk(torch.as_tensor(z, dtype=torch.float32))
        from app.ml.tasks import HEAD_ORDER

        return torch.cat([member.heads[hd.value](h) for hd in HEAD_ORDER], dim=-1).numpy()


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--registry", required=True)
    ap.add_argument("--name", default="hqnn")
    ap.add_argument("--data", default="data")
    ap.add_argument("--molecules", type=int, default=16)
    ap.add_argument("--shots", type=int, default=4000)
    ap.add_argument("--backend", choices=("ibm", "local"), default="ibm")
    ap.add_argument("--out", default="results/ibm_hardware_check.json")
    a = ap.parse_args()

    import pennylane as qml

    reg = Registry(Path(a.registry))
    version = reg.production_version(a.name) or reg.versions(a.name)[-1]
    members, _, scaler, _, card = load_artifact(reg, a.name, version)
    member = members[0]
    cfg = replace(member.cfg.circuit, backend="simulator", shots=None)
    if member.cfg.core != "quantum":
        raise SystemExit(f"{a.name}/{version} has no quantum core")

    prep = pipeline.load_prepared(Path(a.data) / "prepared")
    test = global_split(prep, 0).test
    rng = np.random.default_rng(0)
    rows = np.sort(rng.choice(test, size=min(a.molecules, len(test)), replace=False))
    x = design_matrix(prep, scaler, rows)
    with torch.no_grad():
        angles = member.encoder(torch.as_tensor(x, dtype=torch.float32)).numpy()  # [N, n_qubits]

    exact_dev = qml.device("default.qubit", wires=cfg.n_qubits)
    z_exact = np.stack([np.asarray(make_core(cfg, member.core.weights, exact_dev)(a_)) for a_ in angles])
    with torch.no_grad():
        z_check = member.core(torch.as_tensor(angles)).numpy()
    assert np.allclose(z_exact, z_check, atol=1e-5), "re-built circuit does not match the trained one"

    if a.backend == "ibm":
        dev, device_name = ibm_device(cfg.n_qubits, a.shots)
    else:
        dev, device_name = qml.device("default.qubit", wires=cfg.n_qubits, shots=a.shots, seed=0), "local shot simulator"
    hw_core = make_core(cfg, member.core.weights, dev)
    t0 = time.time()
    # All molecules in one call: PennyLane broadcasts the batch, so the device gets every circuit at once
    # (one IBM job, one queue wait) instead of one job per molecule.
    out = hw_core(angles)
    z_hw = np.stack([np.asarray(v, dtype=float) for v in out], axis=-1)  # [N, n_qubits]
    seconds = time.time() - t0

    out_exact, out_hw = heads(member, z_exact), heads(member, z_hw)
    per_task = {}
    for j, t in enumerate(TASKS):
        if t.key not in card.task_label_counts or not card.task_label_counts[t.key]:
            continue
        if t.kind is Kind.CLASSIFICATION:
            pe, ph = 1 / (1 + np.exp(-out_exact[:, j])), 1 / (1 + np.exp(-out_hw[:, j]))
            per_task[t.key] = {"mean_abs_prob_diff": float(np.mean(np.abs(pe - ph))),
                               "same_call_at_0.5": float(np.mean((pe >= 0.5) == (ph >= 0.5)))}  # fmt: skip
    report = {
        "model": f"{a.name}/{version}", "device": device_name, "shots": a.shots, "molecules": int(len(rows)),
        "wall_seconds": round(seconds, 1),
        "expval_mean_abs_error": float(np.mean(np.abs(z_hw - z_exact))),
        "expval_max_abs_error": float(np.max(np.abs(z_hw - z_exact))),
        "classification_agreement": float(np.mean([v["same_call_at_0.5"] for v in per_task.values()])) if per_task else None,
        "per_task": per_task,
    }  # fmt: skip
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    Path(a.out).write_text(json.dumps(report, indent=2))
    print(json.dumps({k: v for k, v in report.items() if k != "per_task"}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
