"""Curation: standardise, filter, dedupe by InChIKey and resolve conflicting labels.

The same standardisation is used at inference (the platform's validation stage 5) so a molecule
is keyed identically in training data and in a user's query. Every drop is counted by reason in a
`CurationReport`, because silently losing 12% of a dataset is how benchmarks get quietly wrong."""

from __future__ import annotations

import logging
from collections import Counter
from dataclasses import asdict, dataclass, field

import numpy as np
import pandas as pd

from app.chem.elements import ORGANIC_SUBSET
from app.ml.tasks import TASK_BY_KEY, Kind

log = logging.getLogger(__name__)

@dataclass(frozen=True, slots=True)
class CurationConfig:
    canonical_tautomer: bool = True
    organic_only: bool = True
    min_heavy_atoms: int = 3
    max_heavy_atoms: int = 100
    max_mol_weight: float = 1000.0
    n_jobs: int = 1


@dataclass(slots=True)
class StandardMol:
    smiles: str
    inchikey: str
    reason: str | None = None  # set when the molecule is rejected


def standardise(smiles: str, cfg: CurationConfig = CurationConfig()) -> StandardMol:
    """Parse, clean up, keep the largest fragment, neutralise, (canonical tautomer), key."""
    from rdkit import Chem, RDLogger
    from rdkit.Chem import Descriptors, inchi
    from rdkit.Chem.MolStandardize import rdMolStandardize

    RDLogger.DisableLog("rdApp.*")
    if not isinstance(smiles, str) or not smiles.strip():
        return StandardMol("", "", "empty_smiles")
    mol = Chem.MolFromSmiles(smiles.strip())
    if mol is None:
        return StandardMol("", "", "unparseable")
    try:
        mol = rdMolStandardize.Cleanup(mol)
        mol = rdMolStandardize.LargestFragmentChooser(preferOrganic=True).choose(mol)
        mol = rdMolStandardize.Uncharger().uncharge(mol)
        if mol.GetNumHeavyAtoms() > cfg.max_heavy_atoms:  # refused anyway: do not spend minutes on its tautomers first
            return StandardMol("", "", "too_large")
        if cfg.canonical_tautomer:
            mol = rdMolStandardize.TautomerEnumerator().Canonicalize(mol)
        Chem.SanitizeMol(mol)
    except Exception:  # noqa: BLE001 - RDKit raises many types on odd valences
        return StandardMol("", "", "standardisation_failed")

    heavy = mol.GetNumHeavyAtoms()
    if heavy < cfg.min_heavy_atoms:
        return StandardMol("", "", "too_small")
    if heavy > cfg.max_heavy_atoms:
        return StandardMol("", "", "too_large")
    if Descriptors.MolWt(mol) > cfg.max_mol_weight:
        return StandardMol("", "", "mol_weight_over_limit")
    if cfg.organic_only and {a.GetSymbol() for a in mol.GetAtoms()} - ORGANIC_SUBSET:
        return StandardMol("", "", "non_organic_element")
    key = inchi.MolToInchiKey(mol)
    if not key:
        return StandardMol("", "", "no_inchikey")
    return StandardMol(Chem.MolToSmiles(mol), key)


def _std_chunk(args: tuple[list[str], CurationConfig]) -> list[StandardMol]:
    chunk, cfg = args
    return [standardise(s, cfg) for s in chunk]


def standardise_many(smiles: list[str], cfg: CurationConfig) -> list[StandardMol]:
    if cfg.n_jobs <= 1 or len(smiles) < 2000:
        return [standardise(s, cfg) for s in smiles]
    from concurrent.futures import ProcessPoolExecutor

    step = max(500, len(smiles) // (cfg.n_jobs * 4))
    chunks = [(smiles[i : i + step], cfg) for i in range(0, len(smiles), step)]
    with ProcessPoolExecutor(max_workers=cfg.n_jobs) as pool:
        parts = list(pool.map(_std_chunk, chunks))
    return [m for part in parts for m in part]


@dataclass(slots=True)
class CurationReport:
    dataset: str
    rows_in: int = 0
    rows_out: int = 0
    dropped: dict[str, int] = field(default_factory=dict)
    duplicate_groups: int = 0
    conflicts_dropped: dict[str, int] = field(default_factory=dict)
    label_counts: dict[str, int] = field(default_factory=dict)

    def as_dict(self) -> dict:
        return asdict(self)


def resolve_labels(
    values: pd.Series, kind: Kind, max_spread: float | None
) -> float:
    """Collapse the labels of duplicate rows to one value, or NaN when they conflict.

    Classification: strict majority vote (ties are conflicts). Regression: the median, unless the
    labels spread over more than `max_spread`."""
    v = values.dropna()
    if v.empty:
        return float("nan")
    if len(v) == 1:
        return float(v.iloc[0])
    if kind is Kind.CLASSIFICATION:
        ones = float((v == 1).sum())
        if ones * 2 == len(v):
            return float("nan")
        return 1.0 if ones * 2 > len(v) else 0.0
    if max_spread is not None and float(v.max() - v.min()) > max_spread:
        return float("nan")
    return float(v.median())


def curate(
    raw: pd.DataFrame,
    name: str,
    max_spread: float | None,
    cfg: CurationConfig = CurationConfig(),
) -> tuple[pd.DataFrame, CurationReport]:
    """`raw` is `smiles + task columns`. Returns one row per unique molecule (by InChIKey)."""
    task_cols = [c for c in raw.columns if c != "smiles"]
    report = CurationReport(dataset=name, rows_in=len(raw))
    std = standardise_many(raw["smiles"].tolist(), cfg)

    reasons = Counter(m.reason for m in std if m.reason)
    report.dropped = dict(reasons)
    keep = np.array([m.reason is None for m in std])
    df = raw.loc[keep].copy()
    df["inchikey"] = [m.inchikey for m, k in zip(std, keep, strict=True) if k]
    df["smiles"] = [m.smiles for m, k in zip(std, keep, strict=True) if k]

    # Rows with no label for any task are useless; drop before grouping.
    no_label = df[task_cols].isna().all(axis=1)
    if no_label.any():
        report.dropped["no_label"] = int(no_label.sum())
        df = df.loc[~no_label]

    group_sizes = df.groupby("inchikey").size()
    report.duplicate_groups = int((group_sizes > 1).sum())

    smiles_by_key = df.drop_duplicates("inchikey").set_index("inchikey")["smiles"]
    out = pd.DataFrame(index=smiles_by_key.index)
    out["smiles"] = smiles_by_key
    for task in task_cols:
        kind = TASK_BY_KEY[task].kind
        g = df.groupby("inchikey")[task]
        out[task] = g.apply(lambda s, k=kind: resolve_labels(s, k, max_spread))
        kept = int(out[task].notna().sum())
        n_groups_with_label = int(g.apply(lambda s: s.notna().any()).sum())
        report.conflicts_dropped[task] = n_groups_with_label - kept
        report.label_counts[task] = kept

    out = out.dropna(subset=task_cols, how="all").reset_index()
    report.rows_out = len(out)
    return out, report


def merge_multitask(curated: dict[str, pd.DataFrame]) -> pd.DataFrame:
    """Outer-join curated per-dataset frames on InChIKey into one molecules x tasks table.

    If two datasets label the same task for the same molecule, the first dataset (in dict order)
    wins; the conflict count is logged. NaN means "no label", which the loss masks out."""
    tables = []
    for name, df in curated.items():
        t = df.set_index("inchikey")
        t.attrs["dataset"] = name
        tables.append(t)
    if not tables:
        raise ValueError("no datasets to merge")
    merged = tables[0]
    for t in tables[1:]:
        smiles = merged["smiles"].combine_first(t["smiles"])
        shared = [c for c in t.columns if c != "smiles" and c in merged.columns]
        merged = merged.drop(columns="smiles").join(
            t.drop(columns="smiles"), how="outer", rsuffix="__dup"
        )
        for c in shared:
            dup = merged.pop(f"{c}__dup")
            conflict = merged[c].notna() & dup.notna() & (merged[c] != dup)
            if conflict.any():
                log.warning("task %s: %d cross-dataset conflicts, keeping first", c, int(conflict.sum()))
            merged[c] = merged[c].combine_first(dup)
        merged.insert(0, "smiles", smiles)
    return merged.reset_index()
