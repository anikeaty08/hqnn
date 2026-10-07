"""CSV formula-injection defence: cells starting with = + - @ (or tab/CR) are escaped on every
export (security.md, upload-validation.md)."""

from __future__ import annotations

import csv
import io
from collections.abc import Iterable, Sequence

DANGEROUS = ("=", "+", "-", "@", "\t", "\r")


def escape_cell(value: object) -> object:
    """Strings starting with a formula trigger get a leading apostrophe; numbers pass through
    (a genuine negative number is a float, not a string, so it is untouched)."""
    if isinstance(value, str) and value.startswith(DANGEROUS):
        return "'" + value
    return value


def write_csv(header: Sequence[str], rows: Iterable[Sequence[object]]) -> str:
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\n")
    w.writerow([escape_cell(h) for h in header])
    for row in rows:
        w.writerow([escape_cell(c) for c in row])
    return buf.getvalue()
