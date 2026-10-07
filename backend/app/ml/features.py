"""Featurisation: ~200 RDKit descriptors + a 2048-bit Morgan fingerprint (hqnn.md architecture).

The scaler is fit on the *training split only* and travels with the model artifact, so inference
transforms a new molecule exactly as training did."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

import numpy as np

MORGAN_BITS = 2048
MORGAN_RADIUS = 2


def descriptor_names() -> list[str]:
    from rdkit.Chem import Descriptors

    return [name for name, _ in Descriptors._descList]


def _descriptor_fns():
    from rdkit.Chem import Descriptors

    return [fn for _, fn in Descriptors._descList]


def featurise_one(smiles: str) -> tuple[np.ndarray, np.ndarray] | None:
    """(descriptors float32, morgan bits uint8) or None when the SMILES cannot be parsed."""
    from rdkit import Chem, RDLogger
    from rdkit.Chem import rdFingerprintGenerator

    RDLogger.DisableLog("rdApp.*")
    mol = Chem.MolFromSmiles(smiles)
    if mol is None:
        return None
    fns = _descriptor_fns()
    desc = np.full(len(fns), np.nan, dtype=np.float64)
    for i, fn in enumerate(fns):
        try:
            desc[i] = fn(mol)
        except Exception:  # noqa: BLE001 - a few descriptors fail on exotic molecules
            desc[i] = np.nan
    gen = rdFingerprintGenerator.GetMorganGenerator(radius=MORGAN_RADIUS, fpSize=MORGAN_BITS)
    fp = gen.GetFingerprintAsNumPy(mol).astype(np.uint8)
    return desc.astype(np.float32), fp


def _featurise_chunk(chunk: list[str]):
    return [featurise_one(s) for s in chunk]


def featurise(
    smiles: Sequence[str], n_jobs: int = 1
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Returns (descriptors [n, d], fingerprints [n, 2048], ok_mask [n]). Unparseable rows are
    zero-filled and flagged False in the mask rather than raising, so callers decide."""
    smiles = list(smiles)
    n_desc = len(descriptor_names())
    if n_jobs > 1 and len(smiles) > 2000:
        from concurrent.futures import ProcessPoolExecutor

        step = max(500, len(smiles) // (n_jobs * 4))
        chunks = [smiles[i : i + step] for i in range(0, len(smiles), step)]
        with ProcessPoolExecutor(max_workers=n_jobs) as pool:
            results = [r for part in pool.map(_featurise_chunk, chunks) for r in part]
    else:
        results = [featurise_one(s) for s in smiles]
    desc = np.zeros((len(smiles), n_desc), dtype=np.float32)
    fp = np.zeros((len(smiles), MORGAN_BITS), dtype=np.uint8)
    ok = np.zeros(len(smiles), dtype=bool)
    for i, r in enumerate(results):
        if r is not None:
            desc[i], fp[i] = r
            ok[i] = True
        else:
            desc[i] = np.nan
    return desc, fp, ok


@dataclass(slots=True)
class FeatureScaler:
    """Winsorise → median-impute → z-score the descriptor block; drop constant columns.

    Fit on train rows only (no leakage). Fingerprint bits pass through untouched."""

    lo: np.ndarray
    hi: np.ndarray
    median: np.ndarray
    mean: np.ndarray
    std: np.ndarray
    keep: np.ndarray  # boolean mask of retained descriptor columns

    @classmethod
    def fit(cls, desc: np.ndarray, clip_pct: float = 0.5) -> FeatureScaler:
        d = np.where(np.isfinite(desc), desc, np.nan).astype(np.float64)
        with np.errstate(all="ignore"):
            lo = np.nanpercentile(d, clip_pct, axis=0)
            hi = np.nanpercentile(d, 100 - clip_pct, axis=0)
            med = np.nanmedian(d, axis=0)
        lo = np.nan_to_num(lo)
        hi = np.nan_to_num(hi)
        med = np.nan_to_num(med)
        clipped = np.clip(np.where(np.isnan(d), med, d), lo, hi)
        mean = clipped.mean(axis=0)
        std = clipped.std(axis=0)
        keep = std > 1e-8
        return cls(lo, hi, med, mean, np.where(keep, std, 1.0), keep)

    def transform(self, desc: np.ndarray) -> np.ndarray:
        d = np.where(np.isfinite(desc), desc, np.nan).astype(np.float64)
        d = np.where(np.isnan(d), self.median, d)
        d = np.clip(d, self.lo, self.hi)
        z = (d - self.mean) / self.std
        return z[:, self.keep].astype(np.float32)

    @property
    def n_features(self) -> int:
        return int(self.keep.sum())

    def to_dict(self) -> dict:
        return {k: getattr(self, k).tolist() for k in ("lo", "hi", "median", "mean", "std", "keep")}

    @classmethod
    def from_dict(cls, d: dict) -> FeatureScaler:
        return cls(
            *(np.asarray(d[k], dtype=bool if k == "keep" else np.float64) for k in
              ("lo", "hi", "median", "mean", "std", "keep"))
        )


def combine(desc_scaled: np.ndarray, fp: np.ndarray) -> np.ndarray:
    return np.concatenate([desc_scaled, fp.astype(np.float32)], axis=1)


def max_tanimoto(query_fp: np.ndarray, train_fp: np.ndarray, block: int = 512) -> np.ndarray:
    """Max Tanimoto similarity of each query fingerprint to the training set (applicability
    domain). Blocked matrix products keep memory bounded."""
    q = query_fp.astype(np.float32)
    t = train_fp.astype(np.float32)
    t_count = t.sum(axis=1)
    out = np.zeros(len(q), dtype=np.float32)
    for i in range(0, len(q), block):
        qb = q[i : i + block]
        inter = qb @ t.T
        union = qb.sum(axis=1)[:, None] + t_count[None, :] - inter
        sim = np.divide(inter, union, out=np.zeros_like(inter), where=union > 0)
        out[i : i + block] = sim.max(axis=1)
    return out
