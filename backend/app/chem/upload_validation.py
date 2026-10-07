"""Five-stage upload validation (docs/design/upload-validation.md).

    1. file    size, extension, content sniffing, encoding, empty
    2. schema  header, SMILES column, id uniqueness, row limit, typed optional columns
    3. parse   real CSV parser (delimiter detected, quoted newlines, ragged rows), SDF record by record
    4. quality empty SMILES, exact duplicates, same molecule written two ways, formula-injection cells
    5. RDKit   parse + standardise + InChIKey, then warnings (metals, MW > 1000, > 100 heavy atoms, mixtures)

Each stage can stop the pipeline (a file-level *error*) or flag something to know (a *warning*).
Row-level problems never lose the rest of the file. Pure function of the bytes: no I/O, so it runs
inline for small files and chunked inside a worker job for large ones."""

from __future__ import annotations

import csv
import io
import re
from collections import defaultdict
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import PurePath

from app.chem.consts import MW_WARN, HEAVY_WARN
from app.core.csvsafe import DANGEROUS, write_csv

ALLOWED_EXT = {".csv", ".tsv", ".sdf", ".smi"}
SMILES_NAMES = ("smiles", "canonical_smiles", "isomeric_smiles", "smile", "structure", "mol", "molecule")
ID_NAMES = ("id", "mol_id", "molid", "compound_id", "name", "cid", "title")
MAX_ISSUES_STORED = 50_000


@dataclass(frozen=True, slots=True)
class Limits:
    max_bytes: int = 50 * 1024 * 1024
    max_rows: int = 100_000


@dataclass(slots=True)
class Issue:
    severity: str  # error | warning
    code: str
    message: str
    row_no: int | None = None


@dataclass(slots=True)
class ValidRow:
    row_no: int
    smiles: str  # standardised
    inchikey: str
    name: str | None = None
    extra: dict[str, str] = field(default_factory=dict)
    warnings: list[str] = field(default_factory=list)
    duplicate_rows: list[int] = field(default_factory=list)


@dataclass(slots=True)
class Report:
    filename: str
    total_rows: int = 0
    valid: int = 0
    warnings: int = 0
    errors: int = 0
    duplicates_collapsed: int = 0
    smiles_column: str | None = None
    needs_column_choice: list[str] | None = None  # header to pick from when no SMILES column was found
    fatal: bool = False
    encoding: str = "utf-8"
    issues: list[Issue] = field(default_factory=list)
    rows: list[ValidRow] = field(default_factory=list)
    warning_breakdown: dict[str, int] = field(default_factory=dict)
    error_breakdown: dict[str, int] = field(default_factory=dict)

    def add(self, severity: str, code: str, message: str, row_no: int | None = None) -> None:
        bucket = self.error_breakdown if severity == "error" else self.warning_breakdown
        bucket[code] = bucket.get(code, 0) + 1
        if len(self.issues) < MAX_ISSUES_STORED:
            self.issues.append(Issue(severity, code, message, row_no))

    def fail(self, code: str, message: str) -> Report:
        self.fatal = True
        self.add("error", code, message)
        self.errors = sum(self.error_breakdown.values())
        return self

    def summary(self) -> dict:
        return {
            "filename": self.filename, "total_rows": self.total_rows, "valid": self.valid,
            "warnings": self.warnings, "errors": self.errors, "duplicates_collapsed": self.duplicates_collapsed,
            "warning_breakdown": self.warning_breakdown, "error_breakdown": self.error_breakdown,
            "smiles_column": self.smiles_column, "needs_column_choice": self.needs_column_choice, "fatal": self.fatal,
        }

    def issues_csv(self) -> str:
        """Download for the user to fix the source file; formula-injection escaped."""
        return write_csv(["row_no", "severity", "code", "message"], ([i.row_no, i.severity, i.code, i.message] for i in self.issues))


# --- stage 1: file ---------------------------------------------------------------------------


def sniff_kind(data: bytes, ext: str) -> str | None:
    """Content must match the extension; looking at the bytes, not just the name."""
    head = data[:4096]
    if b"\x00" in head:
        return None  # binary
    text = head.decode("utf-8", "ignore")
    if ext == ".sdf":
        return "sdf" if ("M  END" in text or "$$$$" in text or "V2000" in text or "V3000" in text) else None
    if ext in (".csv", ".tsv", ".smi"):
        if "M  END" in text and "V2000" in text:
            return None  # an SDF renamed to .csv
        return ext[1:]
    return None


def decode(data: bytes) -> tuple[str, str, bool]:
    """UTF-8 (BOM stripped if present), then Latin-1 with a warning. → (text, encoding, lossy)"""
    try:
        if data.startswith(b"\xef\xbb\xbf"):
            return data.decode("utf-8-sig"), "utf-8-sig", False
        return data.decode("utf-8"), "utf-8", False
    except UnicodeDecodeError:
        return data.decode("latin-1"), "latin-1", True


# --- stage 3: parsing -----------------------------------------------------------------------


def detect_delimiter(text: str, ext: str) -> str:
    if ext == ".tsv":
        return "\t"
    sample = "\n".join(text.splitlines()[:20])
    counts = {d: sample.count(d) for d in (",", ";", "\t", "|")}
    best = max(counts, key=counts.get)  # type: ignore[arg-type]
    if counts[best] == 0:
        return ","
    try:
        return csv.Sniffer().sniff(sample, delimiters=",;\t|").delimiter
    except csv.Error:
        return best


def parse_delimited(text: str, ext: str, rep: Report) -> tuple[list[str], list[tuple[int, list[str]]]] | None:
    delim = detect_delimiter(text, ext)
    reader = csv.reader(io.StringIO(text, newline=""), delimiter=delim, quotechar='"', strict=False)
    rows: list[tuple[int, list[str]]] = []
    try:
        for record in reader:
            rows.append((reader.line_num, record))
    except csv.Error as exc:
        rep.add("error", "csv_parse_error", f"could not parse the file: {exc}")
        return None
    rows = [(n, r) for n, r in rows if any(c.strip() for c in r)]
    if not rows:
        return None
    if ext == ".smi" and not _looks_like_header(rows[0][1]):
        # SMILES files are often "SMILES name" with no header
        ncols = max(len(r) for _, r in rows[:50])
        return (["smiles", "name"][:ncols] if ncols <= 2 else ["smiles"] + [f"col{i}" for i in range(1, ncols)]), rows
    return [c.strip() for c in rows[0][1]], rows[1:]


def _looks_like_header(cells: list[str]) -> bool:
    return any(c.strip().lower() in SMILES_NAMES for c in cells)


def parse_sdf(text: str, rep: Report) -> tuple[list[str], list[tuple[int, list[str]]]]:
    """Molecule by molecule, so one broken record does not lose the rest. Each record goes through
    its own SDMolSupplier because MolFromMolBlock drops the data fields (the `> <PROP>` items)."""
    from rdkit import Chem

    records = [r for r in re.split(r"\$\$\$\$\r?\n?", text) if r.strip()]
    props: list[dict[str, str]] = []
    smiles: list[tuple[int, str, str]] = []
    for i, rec in enumerate(records, start=1):
        suppl = Chem.SDMolSupplier()
        # keep the blank line that terminates the last data item, then restore the record terminator
        suppl.SetData(rec + ("" if rec.endswith("\n") else "\n") + "$$$$\n", sanitize=False, removeHs=False)
        mol = suppl[0] if len(suppl) else None
        if mol is None:
            rep.add("error", "sdf_record_unparseable", f"record {i} could not be read", i)
            smiles.append((i, "", ""))
            props.append({})
            continue
        try:
            Chem.SanitizeMol(mol)
            smi = Chem.MolToSmiles(mol)
        except Exception as exc:  # noqa: BLE001
            rep.add("error", "sdf_sanitize_failed", f"record {i}: {exc}", i)
            smi = ""
        name = mol.GetProp("_Name").strip() if mol.HasProp("_Name") else ""
        smiles.append((i, smi, name))
        props.append({k: mol.GetProp(k) for k in mol.GetPropNames() if not k.startswith("_")})
    extra_cols = sorted({k for p in props for k in p})
    header = ["smiles", "name", *extra_cols]
    rows = [(i, [smi, name] + [p.get(c, "") for c in extra_cols]) for (i, smi, name), p in zip(smiles, props, strict=True)]
    return header, rows


# --- stage 2/4/5 ----------------------------------------------------------------------------


def find_column(header: list[str], names: tuple[str, ...]) -> str | None:
    lower = {h.lower().strip(): h for h in header}
    for n in names:
        if n in lower:
            return lower[n]
    return None


def _molecule_checks(smiles: str, std_smiles: str, mol_stats: dict) -> list[tuple[str, str]]:
    warns = []
    if mol_stats["non_organic"]:
        warns.append(("non_organic_element", f"contains {', '.join(sorted(mol_stats['non_organic']))}: models are trained on organic molecules"))
    if mol_stats["mw"] > MW_WARN:
        warns.append(("mw_over_1000", f"molecular weight {mol_stats['mw']:.0f} Da is outside the usual small-molecule range"))
    if mol_stats["heavy"] > HEAVY_WARN:
        warns.append(("many_heavy_atoms", f"{mol_stats['heavy']} heavy atoms: slow to dock, unusual for a drug"))
    if mol_stats["fragments"] > 1:
        warns.append(("mixture", "a mixture: only the largest fragment is used"))
    return warns


def validate_upload(
    data: bytes,
    filename: str,
    smiles_column: str | None = None,
    id_column: str | None = None,
    limits: Limits = Limits(),
    progress: Callable[[int, int], None] | None = None,
    should_cancel: Callable[[], bool] | None = None,
) -> Report:
    """Run all five stages. `progress(done, total)` is called as rows are validated (chunked jobs
    report it as `job.progress`); `should_cancel()` is polled between chunks."""
    rep = Report(filename=filename)
    ext = PurePath(filename).suffix.lower()

    # 1. file ------------------------------------------------------------------------------
    if ext not in ALLOWED_EXT:
        return rep.fail("bad_extension", f"{ext or 'no extension'} is not supported; use .csv, .tsv, .sdf or .smi")
    if len(data) == 0 or not data.strip():
        return rep.fail("empty_file", "the file is empty")
    if len(data) > limits.max_bytes:
        return rep.fail("too_large", f"file is {len(data) / 1e6:.1f} MB; the limit is {limits.max_bytes / 1e6:.0f} MB")
    kind = sniff_kind(data, ext)
    if kind is None:
        return rep.fail("content_mismatch", f"the content does not look like a {ext} file")
    text, enc, lossy = decode(data)
    rep.encoding = enc
    if lossy:
        rep.add("warning", "latin1_fallback", "not valid UTF-8; decoded as Latin-1, check special characters")

    # 3. parse (before schema: the header comes from the parse) -----------------------------
    if ext == ".sdf":
        header, rows = parse_sdf(text, rep)
    else:
        parsed = parse_delimited(text, ext, rep)
        if parsed is None:
            return rep.fail("no_rows", "no data rows were found") if not rep.error_breakdown else _finish(rep)
        header, rows = parsed

    # 2. schema ----------------------------------------------------------------------------
    if not header or all(not h for h in header):
        return rep.fail("no_header", "the file has no header row")
    if smiles_column and smiles_column not in header:
        return rep.fail("unknown_column", f"column {smiles_column!r} is not in the file")
    scol = smiles_column or find_column(header, SMILES_NAMES)
    if scol is None:
        rep.needs_column_choice = header
        return rep.fail("smiles_column_missing", "no SMILES column found: pick the column that holds them")
    rep.smiles_column = scol
    if len(rows) > limits.max_rows:
        return rep.fail("too_many_rows", f"{len(rows):,} rows; the limit is {limits.max_rows:,} per upload")
    rep.total_rows = len(rows)
    sidx = header.index(scol)
    icol = id_column or find_column(header, ID_NAMES)
    iidx = header.index(icol) if icol in header else None
    if iidx is not None:
        ids = [r[iidx].strip() for _, r in rows if iidx < len(r) and r[iidx].strip()]
        if len(ids) != len(set(ids)):
            rep.add("warning", "duplicate_ids", f"values in {icol!r} are not unique: ids will be generated")
            iidx = None
    numeric_cols = _numeric_columns(header, rows, sidx)

    # 4 + 5. quality + RDKit, row by row ---------------------------------------------------
    from app.chem.standardize import standardise_with_stats

    ncols = len(header)
    seen_rows: dict[tuple[str, ...], int] = {}
    by_key: dict[str, ValidRow] = {}
    total = len(rows)
    for k, (row_no, cells) in enumerate(rows):
        if should_cancel and k % 500 == 0 and should_cancel():
            break
        if progress and (k % 250 == 0 or k == total - 1):
            progress(k + 1, total)
        if len(cells) != ncols:
            rep.add("error", "ragged_row", f"row has {len(cells)} fields, expected {ncols}", row_no)
            continue
        smi = cells[sidx].strip()
        if not smi:
            rep.add("error", "empty_smiles", "SMILES cell is empty", row_no)
            continue
        sig = tuple(c.strip() for c in cells)
        if sig in seen_rows:
            rep.duplicates_collapsed += 1
            rep.add("warning", "duplicate_row", f"identical to row {seen_rows[sig]}; collapsed", row_no)
            by = next((v for v in by_key.values() if v.row_no == seen_rows[sig]), None)
            if by:
                by.duplicate_rows.append(row_no)
            continue
        seen_rows[sig] = row_no
        res = standardise_with_stats(smi)
        if res.error:
            rep.add("error", "unparseable_smiles" if res.error == "unparseable" else res.error, res.message or res.error, row_no)
            continue
        extra = {h: c.strip() for i, (h, c) in enumerate(zip(header, cells, strict=True)) if i not in (sidx,) and c.strip()}
        for h, c in list(extra.items()):
            if c.startswith(DANGEROUS):
                rep.add("warning", "formula_injection", f"{h!r} starts with {c[0]!r}: stored as text and escaped on export", row_no)
            if h in numeric_cols and not _is_number(c):
                rep.add("warning", "bad_number", f"{h!r}: {c!r} is not a number", row_no)
                extra.pop(h)
        name = cells[iidx].strip() if iidx is not None and iidx < len(cells) and cells[iidx].strip() else None
        existing = by_key.get(res.inchikey)
        if existing is not None:  # same molecule written two ways: collapse, keep both row numbers
            existing.duplicate_rows.append(row_no)
            rep.duplicates_collapsed += 1
            rep.add("warning", "same_molecule", f"same molecule as row {existing.row_no} after standardisation; collapsed", row_no)
            continue
        vr = ValidRow(row_no, res.smiles, res.inchikey, name, extra)
        for code, msg in _molecule_checks(smi, res.smiles, res.stats):
            vr.warnings.append(code)
            rep.add("warning", code, msg, row_no)
        by_key[res.inchikey] = vr
        rep.rows.append(vr)

    return _finish(rep)


def _finish(rep: Report) -> Report:
    rep.valid = len(rep.rows)
    rep.errors = sum(rep.error_breakdown.values())
    rep.warnings = sum(rep.warning_breakdown.values())
    return rep


def _is_number(s: str) -> bool:
    try:
        float(s.replace(",", "."))
        return True
    except ValueError:
        return False


def _numeric_columns(header: list[str], rows: list[tuple[int, list[str]]], sidx: int) -> set[str]:
    """A column is numeric when nearly all non-empty cells (>= 90%) parse as numbers."""
    out = set()
    for i, h in enumerate(header):
        if i == sidx:
            continue
        vals = [r[i].strip() for _, r in rows[:500] if i < len(r) and r[i].strip()]
        if len(vals) >= 3 and sum(_is_number(v) for v in vals) / len(vals) >= 0.9:
            out.add(h)
    return out


_ = defaultdict
