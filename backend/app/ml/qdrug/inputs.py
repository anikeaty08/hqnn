"""Feature sets. Training and inference call the same code, so they cannot drift apart.

    base   2048-bit Morgan (radius 2) + RDKit 2D descriptors (what the release ships)
    rich   base + MACCS keys + hashed count fingerprints (Morgan r3, atom pair, torsion)"""

from __future__ import annotations

from concurrent.futures import ProcessPoolExecutor

import numpy as np

FEATURE_SETS = ("base", "rich")
COUNT_BITS = 1024
EXTRA_WIDTH = 167 + 3 * COUNT_BITS


def _extra_chunk(smiles: list[str]) -> np.ndarray:
    from rdkit import Chem, RDLogger
    from rdkit.Chem import MACCSkeys, rdFingerprintGenerator

    RDLogger.DisableLog("rdApp.*")
    gens = (
        rdFingerprintGenerator.GetMorganGenerator(radius=3, fpSize=COUNT_BITS),
        rdFingerprintGenerator.GetAtomPairGenerator(fpSize=COUNT_BITS),
        rdFingerprintGenerator.GetTopologicalTorsionGenerator(fpSize=COUNT_BITS),
    )
    out = np.zeros((len(smiles), EXTRA_WIDTH), dtype=np.uint8)
    for i, s in enumerate(smiles):
        mol = Chem.MolFromSmiles(s)
        if mol is None:
            continue
        out[i, :167] = np.array(list(MACCSkeys.GenMACCSKeys(mol)), dtype=np.uint8)
        for k, g in enumerate(gens):
            counts = np.minimum(g.GetCountFingerprintAsNumPy(mol), 255)
            start = 167 + k * COUNT_BITS
            out[i, start : start + COUNT_BITS] = counts.astype(np.uint8)
    return out


def extra_features(smiles: list[str], n_jobs: int = 1) -> np.ndarray:
    """Raw uint8 block [n, EXTRA_WIDTH]; `scale_extra` turns it into model input."""
    smiles = list(smiles)
    if n_jobs <= 1 or len(smiles) < 4000:
        return _extra_chunk(smiles)
    step = max(1000, len(smiles) // (n_jobs * 8))
    chunks = [smiles[i : i + step] for i in range(0, len(smiles), step)]
    with ProcessPoolExecutor(max_workers=n_jobs) as pool:
        return np.concatenate(list(pool.map(_extra_chunk, chunks)))


def scale_extra(block: np.ndarray) -> np.ndarray:
    """MACCS bits unchanged; counts -> log1p. Stateless, so nothing to fit or leak."""
    out = block.astype(np.float32)
    out[:, 167:] = np.log1p(out[:, 167:])
    return out


def assemble(desc_scaled: np.ndarray, morgan: np.ndarray, extra: np.ndarray | None) -> np.ndarray:
    parts = [desc_scaled.astype(np.float32), morgan.astype(np.float32)]
    if extra is not None:
        parts.append(scale_extra(extra))
    return np.concatenate(parts, axis=1)
