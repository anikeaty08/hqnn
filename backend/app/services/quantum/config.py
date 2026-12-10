"""What one experiment is configured with."""

from __future__ import annotations

import uuid
from dataclasses import dataclass

from app.core.errors import Invalid
from app.ml import circuit as circ
from app.ml.tasks import TASK_BY_KEY

HARDWARE_MAX_SAMPLES = 64  # real hardware is for small demonstration runs only (queue + cost)
HARDWARE_MAX_EPOCHS = 3
MAX_SWEEP_RUNS = 100


@dataclass(slots=True)
class LabConfig:
    property_key: str
    feature_map: str = "angle"
    qubits: int = 8
    layers: int = 2
    entanglement: str = "ring"
    backend: str = "simulator"
    noise_p: float = 0.0
    seed: int = 0
    epochs: int = 40
    members: int = 1
    train_fraction: float = 1.0
    shots: int = 100
    device_arn: str | None = None
    target_id: uuid.UUID | None = None
    focus: bool = False  # learn only the chosen property: far faster, but such a model can never replace the full one
    name: str | None = None

    def circuit(self) -> circ.CircuitConfig:
        return circ.CircuitConfig(self.feature_map, self.qubits, self.layers, self.entanglement, self.backend, self.noise_p,
                                  shots=self.shots if self.backend == "real_hardware" else None, device_arn=self.device_arn)  # fmt: skip

    def validate(self) -> None:
        if self.property_key not in TASK_BY_KEY:
            raise Invalid(f"unknown property {self.property_key!r}")
        if self.target_id is not None and not isinstance(self.target_id, uuid.UUID):
            try:
                self.target_id = uuid.UUID(str(self.target_id))
            except (TypeError, ValueError) as exc:
                raise Invalid("target_id must be a UUID") from exc
        try:
            c = self.circuit()
        except ValueError as exc:
            raise Invalid(str(exc)) from exc
        if not 0 < self.train_fraction <= 1:
            raise Invalid("train_fraction must be in (0, 1]")
        if self.epochs < 1 or self.epochs > 300:
            raise Invalid("epochs must be between 1 and 300")
        if self.backend == "real_hardware":
            if self.epochs > HARDWARE_MAX_EPOCHS:
                raise Invalid(f"real hardware runs are small demonstrations: at most {HARDWARE_MAX_EPOCHS} epochs")
            if c.n_qubits > 8:
                raise Invalid("real hardware runs use at most 8 qubits")
