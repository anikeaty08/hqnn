"""Pick the best training set-up from a selection run:  python scripts/select_config.py <root> <baseline>

<root>/<name>/hqnn/<version>/metrics.json holds each candidate's per-task validation metrics. Every
candidate is scored by its mean relative gain over the baseline on the tasks both report (ROC-AUC up,
RMSE down; the same rule the registry uses for promotion). Prints JSON with the scores and the winner;
the baseline wins ties, so a change has to earn its place."""

from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.ml.registry import compare_models  # noqa: E402


def val_metrics(root: Path, name: str) -> dict:
    versions = sorted((root / name / "hqnn").glob("v*"))
    if not versions:
        raise SystemExit(f"{name}: no trained version under {root / name}")
    return json.loads((versions[-1] / "metrics.json").read_text())["val"]


def main(root: str, baseline: str) -> None:
    root_p = Path(root)
    base = val_metrics(root_p, baseline)
    report: dict[str, dict] = {baseline: {"mean_relative_gain": 0.0, "wins": 0, "losses": 0}}
    for d in sorted(p.name for p in root_p.iterdir() if p.is_dir() and p.name != baseline):
        try:
            dec = compare_models(val_metrics(root_p, d), base)
        except SystemExit as exc:
            report[d] = {"error": str(exc)}
            continue
        gains = [t["relative_gain"] for t in dec.per_task.values()]
        report[d] = {
            "mean_relative_gain": sum(gains) / len(gains) if gains else float("-inf"),
            "wins": dec.wins, "losses": dec.losses, "ties": dec.ties,
            "worst_task": min(dec.per_task.items(), key=lambda kv: kv[1]["relative_gain"])[0] if gains else None,
        }  # fmt: skip
    scored = {k: v["mean_relative_gain"] for k, v in report.items() if "mean_relative_gain" in v}
    winner = max(scored, key=lambda k: (scored[k], k == baseline))
    print(json.dumps({"winner": winner, "baseline": baseline, "candidates": report}, indent=2))


if __name__ == "__main__":
    main(*sys.argv[1:3])
