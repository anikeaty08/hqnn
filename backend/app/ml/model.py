"""HQNN and its classical twin (docs/design/hqnn.md, diagram hqnn-model).

    features → encoder (MLP → n_qubits numbers in [0, π]) → core → trunk (n_qubits → 64) → 6 heads

`core` is the only thing that differs between the quantum model and the classical baseline: a
variational circuit versus an MLP with about the same number of trainable parameters."""

from __future__ import annotations

import math
from dataclasses import asdict, dataclass, field

import torch
from torch import nn

from app.ml.circuit import CircuitConfig, build_qnode
from app.ml.tasks import HEAD_ORDER, TASK_KEYS, TASKS, head_sizes, tasks_for_head

# TASKS is declared head by head, in HEAD_ORDER, so concatenated head outputs line up with it.
assert [t.key for h in HEAD_ORDER for t in tasks_for_head(h)] == list(TASK_KEYS)


@dataclass(frozen=True, slots=True)
class ModelConfig:
    in_features: int
    core: str = "quantum"  # "quantum" | "classical"
    circuit: CircuitConfig = field(default_factory=CircuitConfig)
    encoder_hidden: tuple[int, ...] = (256, 128)
    trunk_width: int = 64
    dropout: float = 0.1
    weight_init_std: float = 0.3
    classical_hidden: int | None = None  # None → chosen to match the circuit's parameter count

    def to_dict(self) -> dict:
        d = asdict(self)
        d["circuit"] = self.circuit.to_dict()
        return d

    @classmethod
    def from_dict(cls, d: dict) -> ModelConfig:
        d = dict(d)
        d["circuit"] = CircuitConfig(**d["circuit"])
        d["encoder_hidden"] = tuple(d["encoder_hidden"])
        return cls(**d)


def match_hidden(target_params: int, width: int) -> int:
    """Hidden size h of `width → h → width` (with biases) whose parameter count is closest to
    `target_params`: params(h) = 2·width·h + h + width."""
    h = round((target_params - width) / (2 * width + 1))
    return max(1, h)


class Encoder(nn.Module):
    def __init__(self, in_features: int, hidden: tuple[int, ...], out: int, dropout: float):
        super().__init__()
        layers: list[nn.Module] = []
        prev = in_features
        for h in hidden:
            layers += [nn.Linear(prev, h), nn.GELU(), nn.Dropout(dropout)]
            prev = h
        layers.append(nn.Linear(prev, out))
        self.net = nn.Sequential(*layers)

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        return math.pi * torch.sigmoid(self.net(x))  # inputs to the circuit live in [0, π]


class QuantumCore(nn.Module):
    def __init__(self, cfg: CircuitConfig, init_std: float):
        super().__init__()
        self.cfg = cfg
        self.weights = nn.Parameter(init_std * torch.randn(cfg.n_layers, cfg.n_qubits, 3))
        self._run = build_qnode(cfg)

    def forward(self, z: torch.Tensor) -> torch.Tensor:
        return self._run(z, self.weights)  # [B, n_qubits] in [-1, 1]


class ClassicalCore(nn.Module):
    def __init__(self, width: int, hidden: int):
        super().__init__()
        self.net = nn.Sequential(nn.Linear(width, hidden), nn.Tanh(), nn.Linear(hidden, width), nn.Tanh())

    def forward(self, z: torch.Tensor) -> torch.Tensor:
        return self.net(z)  # [-1, 1], the same range as ⟨Z⟩


class MultiTaskNet(nn.Module):
    def __init__(self, cfg: ModelConfig):
        super().__init__()
        self.cfg = cfg
        n = cfg.circuit.n_qubits
        self.encoder = Encoder(cfg.in_features, cfg.encoder_hidden, n, cfg.dropout)
        if cfg.core == "quantum":
            self.core: nn.Module = QuantumCore(cfg.circuit, cfg.weight_init_std)
        elif cfg.core == "classical":
            hidden = cfg.classical_hidden or match_hidden(cfg.circuit.n_params, n)
            self.core = ClassicalCore(n, hidden)
        else:
            raise ValueError("core must be 'quantum' or 'classical'")
        self.trunk = nn.Sequential(nn.Linear(n, cfg.trunk_width), nn.GELU(), nn.Dropout(cfg.dropout))
        self.heads = nn.ModuleDict({h.value: nn.Linear(cfg.trunk_width, k) for h, k in head_sizes().items()})

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        """Raw outputs [B, 47]: logits for classification tasks, standardised values for
        regression tasks, in `TASK_KEYS` order."""
        h = self.trunk(self.core(self.encoder(x)))
        return torch.cat([self.heads[hd.value](h) for hd in HEAD_ORDER], dim=-1)

    def param_counts(self) -> dict[str, int]:
        count = lambda m: sum(p.numel() for p in m.parameters())  # noqa: E731
        enc, core = count(self.encoder), count(self.core)
        rest = count(self.trunk) + count(self.heads)
        return {"encoder": enc, "core": core, "trunk_and_heads": rest, "total": enc + core + rest}


def build_model(cfg: ModelConfig) -> MultiTaskNet:
    return MultiTaskNet(cfg)


def classical_twin(cfg: ModelConfig) -> ModelConfig:
    """The matched baseline: identical except the circuit becomes an MLP."""
    return ModelConfig(
        in_features=cfg.in_features, core="classical", circuit=cfg.circuit,
        encoder_hidden=cfg.encoder_hidden, trunk_width=cfg.trunk_width, dropout=cfg.dropout,
        weight_init_std=cfg.weight_init_std, classical_hidden=None,
    )  # fmt: skip


KINDS = [t.kind.value for t in TASKS]
