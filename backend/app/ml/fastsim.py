"""Batched PyTorch statevector simulator for the 8-qubit variational circuit.

Same circuit as `circuit.build_qnode` (feature maps `angle`, `reupload`, `zz`, `iqp`; Rot per qubit then a
ring of CNOTs per layer; ⟨Z⟩ per qubit) but written as tensor algebra so a whole minibatch runs in
one pass on CPU or GPU and autograd differentiates it. Wire 0 is the most significant bit, as in
PennyLane. `tests/test_fastsim.py` checks outputs and gradients against PennyLane."""

from __future__ import annotations

import math

import torch

from app.ml.circuit import CircuitConfig, entangling_pairs


DENSE_MAX_QUBITS = 8


def _rot_matrices(weights: torch.Tensor) -> torch.Tensor:
    """PennyLane Rot(φ, θ, ω) = RZ(ω) RY(θ) RZ(φ) for weights[..., 3] -> [..., 2, 2] complex."""
    phi, theta, omega = weights[..., 0], weights[..., 1], weights[..., 2]
    c, s = torch.cos(theta / 2), torch.sin(theta / 2)
    a, b = (phi + omega) / 2, (phi - omega) / 2
    # not torch.polar: its magnitude must be >= 0 and sin(θ/2) is negative for θ < 0
    cis = lambda m, ang: torch.complex(m * torch.cos(ang), m * torch.sin(ang))  # noqa: E731
    m00 = cis(c, -a)
    m01 = -cis(s, b)
    m10 = cis(s, -b)
    m11 = cis(c, a)
    return torch.stack([torch.stack([m00, m01], -1), torch.stack([m10, m11], -1)], -2)


def _rx_matrices(x: torch.Tensor) -> torch.Tensor:
    """RX(x) for x[...] -> [..., 2, 2] complex."""
    c, s = torch.cos(x / 2), torch.sin(x / 2)
    z = torch.zeros_like(c)
    m00 = torch.complex(c, z)
    m01 = torch.complex(z, -s)
    return torch.stack([torch.stack([m00, m01], -1), torch.stack([m01, m00], -1)], -2)


def _cnot_ring_index(n: int, pairs: list[tuple[int, int]]) -> torch.Tensor:
    """gather index g with new_state[:, i] = state[:, g[i]] for the CNOTs applied in order."""
    idx = torch.arange(2**n)
    perm = idx.clone()  # perm[i] = basis state that currently sits at position i
    for a, b in pairs:
        bit_a = (idx >> (n - 1 - a)) & 1
        flipped = idx ^ (bit_a << (n - 1 - b))
        perm = perm[flipped]  # CNOT is an involution, so the gather is its own inverse
    return perm


def _z_table(n: int) -> torch.Tensor:
    idx = torch.arange(2**n)
    return torch.stack([1.0 - 2.0 * ((idx >> (n - 1 - q)) & 1).float() for q in range(n)], dim=1)  # [2^n, n]


def _diagonal_pairs(n: int, feature_map: str) -> list[tuple[int, int]]:
    """Qubit pairs carrying a ZZ phase: a ring for `zz`, all pairs for PennyLane's IQPEmbedding."""
    if feature_map == "zz":
        return entangling_pairs(n, "ring")
    return [(a, b) for a in range(n) for b in range(a + 1, n)]


def _kron_all(mats: torch.Tensor) -> torch.Tensor:
    """mats [n, 2, 2] -> kron(mats[0], ..., mats[n-1]) of shape [2^n, 2^n]."""
    out = mats[0]
    for q in range(1, mats.shape[0]):
        out = torch.kron(out, mats[q])
    return out


def _apply_each(state: torch.Tensor, mats: torch.Tensor, n: int) -> torch.Tensor:
    """Apply a per-sample 2x2 gate mats[B, n, 2, 2] to every qubit of state[B, 2^n]."""
    b = state.shape[0]
    for q in range(n):
        s = state.reshape(b, 2**q, 2, 2 ** (n - q - 1))
        s = torch.einsum("bij,bajc->baic", mats[:, q], s)
        state = s.reshape(b, 2**n)
    return state


class FastCircuit(torch.nn.Module):
    """Drop-in for `build_qnode`'s `run`: forward(inputs[B, n], weights[L, n, 3]) -> [B, n]."""

    def __init__(self, cfg: CircuitConfig):
        super().__init__()
        if cfg.backend != "simulator" or cfg.shots is not None:
            raise NotImplementedError("fastsim is the exact noise-free simulator")
        self.cfg = cfg
        n = cfg.n_qubits
        self.register_buffer("cnot", _cnot_ring_index(n, entangling_pairs(n, cfg.entanglement)), persistent=False)
        self.register_buffer("zt", _z_table(n), persistent=False)
        if cfg.feature_map in ("zz", "iqp"):
            pairs = _diagonal_pairs(n, cfg.feature_map)
            self.pairs = pairs
            self.register_buffer("zzt", torch.stack([self.zt[:, a] * self.zt[:, b] for a, b in pairs], dim=1), persistent=False)

    def forward(self, x: torch.Tensor, weights: torch.Tensor) -> torch.Tensor:
        cfg, n = self.cfg, self.cfg.n_qubits
        b = x.shape[0]
        xin = x.float()
        w = weights.float()
        rots = _rot_matrices(w)  # [L, n, 2, 2]
        if cfg.feature_map == "angle":
            # RX on |0> gives (cos(x/2), -i sin(x/2)) per qubit: a product state.
            c, s = torch.cos(xin / 2), torch.sin(xin / 2)
            q = torch.stack([torch.complex(c, torch.zeros_like(c)), torch.complex(torch.zeros_like(s), -s)], -1)  # [B, n, 2]
            state = q[:, 0]
            for k in range(1, n):
                state = (state[:, :, None] * q[:, k, None, :]).reshape(b, -1)
        elif cfg.feature_map in ("zz", "iqp"):
            # Hadamards then only Z and ZZ rotations: a uniform state with a data-dependent phase.
            first = torch.tensor([a for a, _ in self.pairs], device=x.device)
            second = torch.tensor([c for _, c in self.pairs], device=x.device)
            if cfg.feature_map == "zz":
                single, double = 2.0 * xin, 2.0 * (math.pi - xin[:, first]) * (math.pi - xin[:, second])
            else:
                single, double = xin, xin[:, first] * xin[:, second]
            phase = -0.5 * (single @ self.zt.T + double @ self.zzt.T)  # [B, 2^n]
            state = torch.complex(torch.cos(phase), torch.sin(phase)) * 2 ** (-n / 2)
        else:
            state = torch.zeros(b, 2**n, dtype=torch.complex64, device=x.device)
            state[:, 0] = 1.0
        for layer in range(cfg.n_layers):
            if cfg.feature_map == "reupload":
                state = _apply_each(state, _rx_matrices(xin), n)
            if n <= DENSE_MAX_QUBITS:
                state = state @ _kron_all(rots[layer]).T  # same Rot on every sample
            else:  # the 2^n x 2^n matrix would cost far more than applying the gates one by one
                state = _apply_each(state, rots[layer].expand(b, n, 2, 2), n)
            state = state[:, self.cnot]
        probs = state.real**2 + state.imag**2
        return (probs @ self.zt).to(x.dtype)
