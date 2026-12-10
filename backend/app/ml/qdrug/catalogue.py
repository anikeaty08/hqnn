"""Names, units and families of every endpoint a model may report: the 47 the platform started with
(`app.ml.tasks`) plus the rest of the extended release (`endpoints_meta.csv`)."""

from __future__ import annotations

import csv
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from app.ml.tasks import TASK_BY_KEY

META = Path(__file__).with_name("endpoints_meta.csv")


@dataclass(frozen=True, slots=True)
class Endpoint:
    key: str
    name: str
    family: str
    kind: str
    unit: str
    core: bool  # one of the platform's original endpoints (constraints and agents default to these)


@lru_cache
def catalogue() -> dict[str, Endpoint]:
    out = {k: Endpoint(k, t.name, t.head.value, t.kind.value, t.unit, True) for k, t in TASK_BY_KEY.items()}
    with META.open(encoding="utf-8", newline="") as f:
        for row in csv.DictReader(f):
            if row["key"] not in out:
                out[row["key"]] = Endpoint(row["key"], row["name"], row["family"], row["kind"], row["unit"], False)
    return out


def is_core(key: str) -> bool:
    """True for the original endpoints and for keys this catalogue does not know."""
    e = catalogue().get(key)
    return e is None or e.core
