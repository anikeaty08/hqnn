"""Model registry on the filesystem/S3-synced directory, plus the promotion rule.

    <root>/<name>/<version>/{config.json, members.pt, feature_scaler.json, target_scalers.json,
                             train_fp.npz, metrics.json, card.json}
    <root>/<name>/PRODUCTION     → one line: the production version

A model is `candidate` on creation and is promoted only if it beats production on the validation
split (hqnn.md "Promotion to production"). Old versions are `archived`, never deleted, so every
old prediction still points at the exact version that made it."""

from __future__ import annotations

import json
import os
import tempfile
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from pathlib import Path

from app.ml.metrics import HIGHER_IS_BETTER, PRIMARY_METRIC
from app.ml.tasks import TASK_BY_KEY

STATUSES = ("candidate", "production", "archived")


class RegistryError(RuntimeError):
    pass


def _atomic_write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent)
    with os.fdopen(fd, "w") as f:
        f.write(text)
    os.replace(tmp, path)  # readers see the old or the new pointer, never half of one


@dataclass(slots=True)
class ModelCard:
    name: str
    version: str
    status: str
    created_at: str
    dataset_sha256: str
    code_commit: str
    n_members: int
    seeds: list[int]
    param_counts: dict[str, int]
    task_label_counts: dict[str, int]
    notes: str = ""

    def to_json(self) -> str:
        return json.dumps(asdict(self), indent=2)


@dataclass(slots=True)
class PromotionDecision:
    promote: bool
    reason: str
    wins: int
    losses: int
    ties: int
    per_task: dict[str, dict]

    def as_dict(self) -> dict:
        return asdict(self)


def compare_models(candidate: dict[str, dict[str, float]], production: dict[str, dict[str, float]]) -> PromotionDecision:
    """Per shared task, compare the primary metric (ROC-AUC up, RMSE down). The candidate must win
    strictly more tasks than it loses, and not lose more than 5% relative on any task. With no
    production model (or no shared task) there is nothing to regress, so it is promoted."""
    shared = [t for t in candidate if t in production and t in TASK_BY_KEY]
    if not production:
        return PromotionDecision(True, "no production model yet", 0, 0, 0, {})
    if not shared:
        return PromotionDecision(False, "no task in common with production to compare on", 0, 0, 0, {})
    per_task: dict[str, dict] = {}
    wins = losses = ties = 0
    worst_rel = 0.0
    for t in shared:
        metric = PRIMARY_METRIC[TASK_BY_KEY[t].kind.value]
        c, p = candidate[t].get(metric), production[t].get(metric)
        if c is None or p is None or c != c or p != p:
            continue
        gain = (c - p) if metric in HIGHER_IS_BETTER else (p - c)
        rel = gain / max(abs(p), 1e-9)
        per_task[t] = {"metric": metric, "candidate": c, "production": p, "relative_gain": rel}
        if abs(rel) < 1e-4:
            ties += 1
        elif gain > 0:
            wins += 1
        else:
            losses += 1
            worst_rel = min(worst_rel, rel)
    if wins + losses + ties == 0:
        return PromotionDecision(False, "no comparable metrics", 0, 0, 0, per_task)
    if wins > losses and worst_rel > -0.05:
        return PromotionDecision(True, f"beats production on {wins} task(s), loses on {losses}", wins, losses, ties, per_task)
    why = (
        f"regresses {abs(worst_rel):.1%} on a task" if worst_rel <= -0.05
        else f"wins {wins} vs loses {losses}: not strictly better"
    )
    return PromotionDecision(False, why, wins, losses, ties, per_task)


class Registry:
    def __init__(self, root: Path):
        self.root = Path(root)

    def _dir(self, name: str, version: str) -> Path:
        return self.root / name / version

    def versions(self, name: str) -> list[str]:
        d = self.root / name
        return sorted(p.name for p in d.iterdir() if p.is_dir()) if d.exists() else []

    def new_version(self, name: str) -> str:
        return datetime.now(UTC).strftime("v%Y%m%d%H%M%S%f")

    def production_version(self, name: str) -> str | None:
        p = self.root / name / "PRODUCTION"
        return p.read_text().strip() if p.exists() else None

    def card(self, name: str, version: str) -> ModelCard:
        p = self._dir(name, version) / "card.json"
        if not p.exists():
            raise RegistryError(f"unknown model {name}/{version}")
        return ModelCard(**json.loads(p.read_text()))

    def metrics(self, name: str, version: str) -> dict[str, dict[str, float]]:
        p = self._dir(name, version) / "metrics.json"
        return json.loads(p.read_text()).get("val", {}) if p.exists() else {}

    def set_status(self, name: str, version: str, status: str) -> None:
        if status not in STATUSES:
            raise RegistryError(f"bad status {status}")
        card = self.card(name, version)
        card.status = status
        _atomic_write(self._dir(name, version) / "card.json", card.to_json())

    def promote(self, name: str, version: str, override: bool = False) -> PromotionDecision:
        """Promote only if it beats production; `override=True` is the user's explicit choice."""
        card = self.card(name, version)
        if card.status == "archived":
            raise RegistryError("archived versions cannot be promoted")
        current = self.production_version(name)
        prod_metrics = self.metrics(name, current) if current and current != version else {}
        decision = compare_models(self.metrics(name, version), prod_metrics)
        if current and current != version and (self._dir(name, current) / "model.pt").exists():
            # a v2 model records no per-task validation metrics, so nothing can be shown to beat it
            decision = PromotionDecision(False, "production is a QDrugNet v2 model: promoting over it needs an override", 0, 0, 0, {})
        if not decision.promote and not override:
            return decision
        if current and current != version:
            self.set_status(name, current, "archived")
        self.set_status(name, version, "production")
        _atomic_write(self.root / name / "PRODUCTION", version + "\n")
        if not decision.promote:
            decision.promote, decision.reason = True, f"override: {decision.reason}"
        return decision
