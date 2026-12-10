"""The v2 network: a residual backbone with an optional side branch through an 8-qubit circuit.

    features → stem → residual blocks → h ──────────────────────────────┐
                                        └→ 8 angles → core → 8 values ──┴→ concat → one output per endpoint

Round 2 showed that forcing everything through the 8-wide circuit loses accuracy, so the circuit is
now *beside* the backbone: it can add information and cannot remove any. `core` selects what sits in
the branch: nothing (`none`), a parameter-matched MLP (`twin`) or the circuit (`quantum`). Any claim
about the circuit is the difference between `quantum` and the other two."""

from __future__ import annotations

import math
from dataclasses import asdict, dataclass

import torch
from torch import nn

from app.ml.circuit import CircuitConfig
from app.ml.fastsim import FastCircuit

CORES = ("none", "twin", "quantum")


@dataclass(frozen=True, slots=True)
class NetConfig:
    in_features: int
    n_outputs: int
    core: str = "none"
    width: int = 1024
    blocks: int = 2
    dropout: float = 0.3
    input_dropout: float = 0.1
    n_qubits: int = 8
    n_layers: int = 4

    def to_dict(self) -> dict:
        return asdict(self)


class Block(nn.Module):
    def __init__(self, width: int, dropout: float):
        super().__init__()
        self.net = nn.Sequential(
            nn.LayerNorm(width), nn.Linear(width, width), nn.GELU(), nn.Dropout(dropout), nn.Linear(width, width), nn.Dropout(dropout)
        )

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        return x + self.net(x)


class QDrugNet(nn.Module):
    def __init__(self, cfg: NetConfig):
        super().__init__()
        if cfg.core not in CORES:
            raise ValueError(f"core must be one of {CORES}")
        self.cfg = cfg
        n = cfg.n_qubits
        self.stem = nn.Sequential(nn.Dropout(cfg.input_dropout), nn.Linear(cfg.in_features, cfg.width), nn.GELU(), nn.Dropout(cfg.dropout))
        self.blocks = nn.Sequential(*[Block(cfg.width, cfg.dropout) for _ in range(cfg.blocks)])
        self.norm = nn.LayerNorm(cfg.width)
        if cfg.core != "none":
            self.to_angles = nn.Linear(cfg.width, n)
        if cfg.core == "quantum":
            self.circuit = FastCircuit(CircuitConfig(n_qubits=n, n_layers=cfg.n_layers))
            self.q_weights = nn.Parameter(0.3 * torch.randn(cfg.n_layers, n, 3))
        elif cfg.core == "twin":
            hidden = max(1, round((cfg.n_layers * n * 3 - n) / (2 * n + 1)))
            self.twin = nn.Sequential(nn.Linear(n, hidden), nn.Tanh(), nn.Linear(hidden, n), nn.Tanh())
        self.head = nn.Linear(cfg.width + (n if cfg.core != "none" else 0), cfg.n_outputs)

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        """Logits for classification endpoints, standardised values for regression endpoints."""
        h = self.norm(self.blocks(self.stem(x)))
        if self.cfg.core != "none":
            angles = math.pi * torch.sigmoid(self.to_angles(h))
            side = self.circuit(angles, self.q_weights) if self.cfg.core == "quantum" else self.twin(angles)
            h = torch.cat([h, side], dim=-1)
        return self.head(h)
