"""Public dataset registry and cached, checksummed downloads (docs/design/hqnn.md, ml-pipeline).

Every spec maps raw columns onto task keys from `tasks.py`. A dataset's *version* is the SHA-256
of its raw bytes, recorded in the manifest, so every reported number can be rebuilt."""

from __future__ import annotations

import gzip
import hashlib
import io
import logging
import time
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
import pandas as pd

from app.ml.tasks import TASK_BY_KEY, Kind

log = logging.getLogger(__name__)

DEEPCHEM = "https://deepchemdata.s3-us-west-1.amazonaws.com/datasets"


@dataclass(frozen=True, slots=True)
class DatasetSpec:
    name: str
    source: str  # "url" | "tdc" | "tdc_dti" | "computed"
    smiles_col: str
    labels: Mapping[str, str]  # raw column -> task key
    url: str | None = None
    tdc_name: str | None = None
    transform: Callable[[pd.DataFrame], pd.DataFrame] | None = None
    # Largest tolerated disagreement between duplicate regression labels (label units).
    max_spread: float | None = 1.0
    notes: str = ""
    extra: Mapping[str, str] = field(default_factory=dict)


def _bace(df: pd.DataFrame) -> pd.DataFrame:
    df = df.rename(columns={"mol": "smiles"})
    return df


def _davis_to_pkd(df: pd.DataFrame) -> pd.DataFrame:
    kd_nm = df["Y"].clip(lower=1e-3)
    df = df.assign(Y=-np.log10(kd_nm * 1e-9))
    return df


_tox21_labels = {
    a: f"tox21_{a.lower().replace('-', '_')}"
    for a in (
        "NR-AR", "NR-AR-LBD", "NR-AhR", "NR-Aromatase", "NR-ER", "NR-ER-LBD",
        "NR-PPAR-gamma", "SR-ARE", "SR-ATAD5", "SR-HSE", "SR-MMP", "SR-p53",
    )
}  # fmt: skip


def _tdc(name: str, tdc_name: str, task: str, **kw) -> DatasetSpec:
    return DatasetSpec(name, "tdc", "Drug", {"Y": task}, tdc_name=tdc_name, **kw)


REGISTRY: dict[str, DatasetSpec] = {
    s.name: s
    for s in [
        DatasetSpec("tox21", "url", "smiles", _tox21_labels, url=f"{DEEPCHEM}/tox21.csv.gz"),
        DatasetSpec("clintox", "url", "smiles", {"CT_TOX": "clintox"}, url=f"{DEEPCHEM}/clintox.csv.gz"),
        DatasetSpec(
            "bace", "url", "smiles", {"Class": "bace_inhibition", "pIC50": "bace_pic50"},
            url=f"{DEEPCHEM}/bace.csv", transform=_bace, max_spread=1.0,
        ),
        DatasetSpec("hiv", "url", "smiles", {"HIV_active": "hiv_inhibition"}, url=f"{DEEPCHEM}/HIV.csv"),
        DatasetSpec(
            "esol", "url", "smiles",
            {"measured log solubility in mols per litre": "solubility_logs"},
            url=f"{DEEPCHEM}/delaney-processed.csv",
        ),
        DatasetSpec("lipophilicity", "url", "smiles", {"exp": "lipophilicity_logd"}, url=f"{DEEPCHEM}/Lipophilicity.csv"),
        DatasetSpec("freesolv", "url", "smiles", {"expt": "hydration_free_energy"}, url=f"{DEEPCHEM}/SAMPL.csv", max_spread=1.5),
        _tdc("herg", "hERG", "herg"),
        _tdc("ames", "AMES", "ames"),
        _tdc("dili", "DILI", "dili"),
        _tdc("ld50", "LD50_Zhu", "ld50", max_spread=1.0),
        _tdc("carcinogens", "Carcinogens_Lagunin", "carcinogenicity"),
        _tdc("skin", "Skin Reaction", "skin_reaction"),
        _tdc("caco2", "Caco2_Wang", "caco2", max_spread=1.0),
        _tdc("hia", "HIA_Hou", "hia"),
        _tdc("pgp", "Pgp_Broccatelli", "pgp"),
        _tdc("f20", "Bioavailability_Ma", "f20"),
        _tdc("pampa", "PAMPA_NCATS", "pampa"),
        _tdc("bbb", "BBB_Martins", "bbb"),
        _tdc("ppb", "PPBR_AZ", "ppb", max_spread=10.0),
        _tdc("vdss", "VDss_Lombardo", "vdss", max_spread=1.0),
        _tdc("cyp1a2", "CYP1A2_Veith", "cyp1a2_inhibitor"),
        _tdc("cyp2c9", "CYP2C9_Veith", "cyp2c9_inhibitor"),
        _tdc("cyp2c19", "CYP2C19_Veith", "cyp2c19_inhibitor"),
        _tdc("cyp2d6", "CYP2D6_Veith", "cyp2d6_inhibitor"),
        _tdc("cyp3a4", "CYP3A4_Veith", "cyp3a4_inhibitor"),
        _tdc("cyp2c9_sub", "CYP2C9_Substrate_CarbonMangels", "cyp2c9_substrate"),
        _tdc("cyp2d6_sub", "CYP2D6_Substrate_CarbonMangels", "cyp2d6_substrate"),
        _tdc("cyp3a4_sub", "CYP3A4_Substrate_CarbonMangels", "cyp3a4_substrate"),
        _tdc("clearance_hepatocyte", "Clearance_Hepatocyte_AZ", "clearance_hepatocyte", max_spread=None),
        _tdc("clearance_microsome", "Clearance_Microsome_AZ", "clearance_microsome", max_spread=None),
        _tdc("half_life", "Half_Life_Obach", "half_life", max_spread=None),
        DatasetSpec(
            "davis", "tdc_dti", "Drug", {"Y": "davis_affinity"}, tdc_name="DAVIS",
            transform=_davis_to_pkd, max_spread=None,
            notes="Drug-target pairs aggregated to the per-drug mean pKd (molecule-only model).",
        ),
        DatasetSpec(
            "kiba", "tdc_dti", "Drug", {"Y": "kiba_affinity"}, tdc_name="KIBA", max_spread=None,
            notes="Drug-target pairs aggregated to the per-drug mean KIBA score.",
        ),
        DatasetSpec(
            "qed", "computed", "smiles", {"qed": "qed"},
            notes="RDKit QED computed on the pooled molecule set; the head learns it and is "
            "checked against the exact value.",
        ),
    ]
}

for _spec in REGISTRY.values():
    for _task in _spec.labels.values():
        assert _task in TASK_BY_KEY, f"{_spec.name}: unknown task {_task}"

# Every task has at least one dataset that labels it.
_covered = {t for s in REGISTRY.values() for t in s.labels.values()}
assert _covered == set(TASK_BY_KEY), f"uncovered tasks: {set(TASK_BY_KEY) - _covered}"


class DatasetError(RuntimeError):
    pass


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _download(url: str, dest: Path, retries: int = 4, timeout: float = 120.0) -> bytes:
    import httpx

    last: Exception | None = None
    for attempt in range(retries):
        try:
            with httpx.Client(follow_redirects=True, timeout=timeout) as client:
                r = client.get(url)
                r.raise_for_status()
                dest.parent.mkdir(parents=True, exist_ok=True)
                tmp = dest.with_suffix(dest.suffix + ".part")
                tmp.write_bytes(r.content)
                tmp.replace(dest)  # atomic: a crash never leaves a truncated cache file
                return r.content
        except Exception as exc:  # noqa: BLE001 - retry any transport failure
            last = exc
            time.sleep(2**attempt)
    raise DatasetError(f"download failed for {url}: {last}")


def _read_csv_bytes(data: bytes, name: str) -> pd.DataFrame:
    if data[:2] == b"\x1f\x8b":
        data = gzip.decompress(data)
    return pd.read_csv(io.BytesIO(data))


@dataclass(slots=True)
class RawDataset:
    spec: DatasetSpec
    frame: pd.DataFrame  # columns: smiles + one per task key
    version: str  # sha256 of the raw bytes (or of the frame for computed/tdc sources)


def load_raw(
    spec: DatasetSpec,
    cache_dir: Path,
    pooled_smiles: list[str] | None = None,
) -> RawDataset:
    """Load one dataset into a `smiles + task columns` frame. Raises DatasetError, never returns
    a partial frame."""
    if spec.source == "url":
        assert spec.url
        dest = cache_dir / "raw" / Path(spec.url).name
        data = dest.read_bytes() if dest.exists() else _download(spec.url, dest)
        df = _read_csv_bytes(data, spec.name)
        version = sha256_bytes(data)
    elif spec.source in ("tdc", "tdc_dti"):
        df, version = _load_tdc(spec, cache_dir)
    elif spec.source == "computed":
        if not pooled_smiles:
            raise DatasetError("computed dataset needs the pooled molecules of the other datasets")
        df = _compute_qed(pooled_smiles)
        version = sha256_bytes("\n".join(sorted(pooled_smiles)).encode())
    else:
        raise DatasetError(f"unknown source {spec.source!r}")

    if spec.transform:
        df = spec.transform(df)
    if spec.source == "tdc_dti":
        df = df.groupby(spec.smiles_col, as_index=False)["Y"].mean()
    missing = [c for c in [spec.smiles_col, *spec.labels] if c not in df.columns]
    if missing:
        raise DatasetError(f"{spec.name}: expected columns missing: {missing}")

    out = pd.DataFrame({"smiles": df[spec.smiles_col].astype(str)})
    for raw_col, task in spec.labels.items():
        out[task] = pd.to_numeric(df[raw_col], errors="coerce")
    for task in spec.labels.values():
        if TASK_BY_KEY[task].kind is Kind.CLASSIFICATION:
            bad = ~out[task].isin([0, 1]) & out[task].notna()
            if bad.any():
                raise DatasetError(f"{spec.name}/{task}: non-binary labels in a binary task")
    return RawDataset(spec, out, version)


def _load_tdc(spec: DatasetSpec, cache_dir: Path) -> tuple[pd.DataFrame, str]:
    try:
        if spec.source == "tdc_dti":
            from tdc.multi_pred import DTI

            data = DTI(name=spec.tdc_name, path=str(cache_dir / "tdc"))
        else:
            if spec.tdc_name in ("hERG", "AMES", "DILI", "LD50_Zhu", "Carcinogens_Lagunin", "Skin Reaction"):
                from tdc.single_pred import Tox

                data = Tox(name=spec.tdc_name, path=str(cache_dir / "tdc"))
            else:
                from tdc.single_pred import ADME

                data = ADME(name=spec.tdc_name, path=str(cache_dir / "tdc"))
        df = data.get_data()
    except ImportError as exc:
        raise DatasetError("PyTDC is required for this dataset: pip install PyTDC") from exc
    except Exception as exc:  # noqa: BLE001
        raise DatasetError(f"{spec.name}: TDC download failed: {exc}") from exc
    version = sha256_bytes(pd.util.hash_pandas_object(df, index=False).values.tobytes())
    return df, version


def _compute_qed(smiles: list[str]) -> pd.DataFrame:
    from rdkit import Chem
    from rdkit.Chem import QED

    rows = []
    for s in smiles:
        mol = Chem.MolFromSmiles(s)
        if mol is not None:
            rows.append((s, QED.qed(mol)))
    return pd.DataFrame(rows, columns=["smiles", "qed"])
