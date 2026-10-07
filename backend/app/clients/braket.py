"""Amazon Braket: cost/runtime estimates shown *before* a real-hardware run is approved, and the
device list. Execution goes through the PennyLane-Braket plugin (`ml.circuit.build_device`).

Prices are configuration, not code: they change, so they are a table to review, not a promise."""

from __future__ import annotations

from dataclasses import dataclass

# device ARN → (per-task USD, per-shot USD, typical queue minutes). Review against the AWS price list.
DEVICES: dict[str, tuple[float, float, int]] = {
    "arn:aws:braket:us-east-1::device/qpu/ionq/Aria-1": (0.30, 0.01, 45),
    "arn:aws:braket:us-east-1::device/qpu/ionq/Forte-1": (0.30, 0.08, 60),
    "arn:aws:braket:us-west-1::device/qpu/rigetti/Ankaa-3": (0.30, 0.0009, 30),
    "arn:aws:braket:::device/quantum-simulator/amazon/sv1": (0.0, 0.0, 0),
}
DEFAULT_DEVICE = "arn:aws:braket:us-west-1::device/qpu/rigetti/Ankaa-3"
SECONDS_PER_TASK = 4.0  # execution only, queue time is separate


@dataclass(frozen=True, slots=True)
class HardwareEstimate:
    device_arn: str
    tasks: int
    shots: int
    cents: int
    run_seconds: int
    queue_minutes: int

    def as_dict(self) -> dict:
        return {"device_arn": self.device_arn, "tasks": self.tasks, "shots": self.shots, "est_cents": self.cents,
                "est_run_seconds": self.run_seconds, "est_queue_minutes": self.queue_minutes}  # fmt: skip


def estimate(device_arn: str, n_samples: int, n_params: int, epochs: int, shots: int) -> HardwareEstimate:
    """Parameter-shift needs 2 circuit evaluations per trainable parameter per sample per epoch
    (plus one forward pass) — which is why hardware runs are small demonstrations only."""
    task_price, shot_price, queue = DEVICES.get(device_arn, DEVICES[DEFAULT_DEVICE])
    tasks = n_samples * epochs * (2 * n_params + 1)
    cents = int(round(100 * tasks * (task_price + shot_price * shots)))
    return HardwareEstimate(device_arn, tasks, shots, cents, int(tasks * SECONDS_PER_TASK), queue)
