"""The 47 learned endpoints and the six multi-task heads (docs/design/hqnn.md).

A `Task` is one learned endpoint. Heads group tasks that share a readout layer; the circuit and
trunk underneath are shared by all of them.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum


class Kind(StrEnum):
    CLASSIFICATION = "classification"
    REGRESSION = "regression"


class Head(StrEnum):
    TOXICITY = "toxicity"
    ADME = "adme"
    PHYSCHEM = "physchem"
    BIOACTIVITY = "bioactivity"
    BINDING = "binding"
    DRUG_LIKENESS = "drug_likeness"


@dataclass(frozen=True, slots=True)
class Task:
    key: str
    name: str
    head: Head
    kind: Kind
    unit: str = ""
    weight: float = 1.0


def _c(key: str, name: str, head: Head) -> Task:
    return Task(key, name, head, Kind.CLASSIFICATION)


def _r(key: str, name: str, head: Head, unit: str = "") -> Task:
    return Task(key, name, head, Kind.REGRESSION, unit)


TOX21_ASSAYS = (
    "NR-AR", "NR-AR-LBD", "NR-AhR", "NR-Aromatase", "NR-ER", "NR-ER-LBD",
    "NR-PPAR-gamma", "SR-ARE", "SR-ATAD5", "SR-HSE", "SR-MMP", "SR-p53",
)  # fmt: skip

_TOX = [_c(f"tox21_{a.lower().replace('-', '_')}", f"Tox21 {a}", Head.TOXICITY) for a in TOX21_ASSAYS]
_TOX += [
    _c("clintox", "ClinTox", Head.TOXICITY),
    _c("herg", "hERG blockade", Head.TOXICITY),
    _c("ames", "AMES mutagenicity", Head.TOXICITY),
    _c("dili", "Drug-induced liver injury", Head.TOXICITY),
    _r("ld50", "Acute toxicity LD50", Head.TOXICITY, "log(1/(mol/kg))"),
    _c("carcinogenicity", "Carcinogenicity", Head.TOXICITY),
    _c("skin_reaction", "Skin reaction", Head.TOXICITY),
]

_ADME = [
    _r("caco2", "Caco-2 permeability", Head.ADME, "log cm/s"),
    _c("hia", "Human intestinal absorption", Head.ADME),
    _c("pgp", "P-glycoprotein inhibition", Head.ADME),
    _c("f20", "Bioavailability F20%", Head.ADME),
    _c("pampa", "PAMPA permeability", Head.ADME),
    _c("bbb", "Blood-brain barrier penetration", Head.ADME),
    _r("ppb", "Plasma protein binding", Head.ADME, "%"),
    _r("vdss", "Volume of distribution", Head.ADME, "log L/kg"),
]
_ADME += [
    _c(f"cyp{n.lower()}_inhibitor", f"CYP{n} inhibitor", Head.ADME)
    for n in ("1A2", "2C9", "2C19", "2D6", "3A4")
]
_ADME += [
    _c(f"cyp{n.lower()}_substrate", f"CYP{n} substrate", Head.ADME) for n in ("2C9", "2D6", "3A4")
]
_ADME += [
    _r("clearance_hepatocyte", "Hepatocyte clearance", Head.ADME, "uL/min/10^6 cells"),
    _r("clearance_microsome", "Microsomal clearance", Head.ADME, "mL/min/g"),
    _r("half_life", "Half-life", Head.ADME, "h"),
]

_PHYS = [
    _r("solubility_logs", "Aqueous solubility (logS)", Head.PHYSCHEM, "log mol/L"),
    _r("lipophilicity_logd", "Lipophilicity (logD)", Head.PHYSCHEM),
    _r("hydration_free_energy", "Hydration free energy", Head.PHYSCHEM, "kcal/mol"),
]
_BIO = [
    _c("bace_inhibition", "BACE-1 inhibition", Head.BIOACTIVITY),
    _c("hiv_inhibition", "HIV replication inhibition", Head.BIOACTIVITY),
]
_BIND = [
    _r("bace_pic50", "BACE pIC50", Head.BINDING, "pIC50"),
    _r("davis_affinity", "Davis kinase affinity", Head.BINDING, "pKd"),
    _r("kiba_affinity", "KIBA kinase affinity", Head.BINDING, "KIBA score"),
]
_DL = [_r("qed", "QED drug-likeness", Head.DRUG_LIKENESS)]

TASKS: tuple[Task, ...] = tuple(_TOX + _ADME + _PHYS + _BIO + _BIND + _DL)
TASK_BY_KEY: dict[str, Task] = {t.key: t for t in TASKS}
TASK_KEYS: tuple[str, ...] = tuple(t.key for t in TASKS)
HEAD_ORDER: tuple[Head, ...] = tuple(Head)

assert len(TASKS) == 47, "the design commits to 47 learned endpoints"
assert len(TASK_BY_KEY) == len(TASKS), "duplicate task key"


def tasks_for_head(head: Head) -> list[Task]:
    return [t for t in TASKS if t.head == head]


def head_sizes() -> dict[Head, int]:
    return {h: len(tasks_for_head(h)) for h in HEAD_ORDER}


# The five properties assigned in the brief: one representative task each (hqnn.md).
BENCHMARK_TASKS: dict[str, str] = {
    "toxicity": "tox21_sr_p53",
    "solubility": "solubility_logs",
    "bioactivity": "bace_inhibition",
    "drug_likeness": "qed",
    "binding_affinity": "bace_pic50",
}
