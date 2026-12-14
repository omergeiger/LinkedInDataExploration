"""Shared paths and loaders for the LinkedIn export.

Scripts read the raw export from data/raw/ and write only to data/derived/.
Nothing here prints data; callers decide what to output.
"""
from __future__ import annotations

import csv
import io
import os
import re
from pathlib import Path

import pandas as pd

REPO = Path(__file__).resolve().parents[2]


def _find_export() -> Path:
    """The extracted export: $LINKEDIN_EXPORT, else the newest data/raw/export_*/ folder,
    else data/raw/ itself. Any account's archive works; nothing here is tied to one export."""
    if os.environ.get("LINKEDIN_EXPORT"):
        return Path(os.environ["LINKEDIN_EXPORT"])
    raw = REPO / "data/raw"
    found = sorted(p for p in raw.glob("export_*") if p.is_dir())
    return found[-1] if found else raw


_raw_cache: Path | None = None
_DATE_RE = re.compile(r"\d{4}-\d{2}-\d{2}")


def _raw() -> Path:
    """The export folder, looked up on first use only: importing this module (as the
    analysis scripts do) never touches the export folder."""
    global _raw_cache
    if _raw_cache is None:
        _raw_cache = _find_export()
    return _raw_cache


def __getattr__(name: str):
    """C.RAW and C.EXPORT_DATE, resolved lazily (pipeline scripts only)."""
    if name == "RAW":
        return _raw()
    if name == "EXPORT_DATE":   # from the folder name, if it carries one
        m = _DATE_RE.search(_raw().name)
        return m.group(0) if m else ""
    raise AttributeError(name)
DERIVED = Path(os.environ.get("LINKEDIN_DERIVED", REPO / "data/derived"))  # override to keep accounts apart
PSEUDO = DERIVED / "pseudo"          # pseudonymized copies: Claude may read these
PRIVATE = DERIVED / "private"        # code table, people lists, review samples: Claude never reads
EDA = DERIVED / "eda"
ANALYSIS = DERIVED / "analysis"     # reports of the specific analyses (codes only)
SCHEMA = REPO / "reference" / "linkedin_data_model.md"   # LinkedIn's format, any account (committed, by hand)
HE_WORDS = REPO / "reference/he_50k.txt"   # committed Hebrew word frequencies (reference/README.md)

# Account files: schema only, never loaded for stats (decided 2026-12-08).
ACCOUNT_FILES = {
    "Logins.csv", "Security Challenges.csv", "Receipts_v2.csv",
    "Verifications/Verifications.csv", "Private_identity_asset.csv",
    "Ad_Targeting.csv", "Inferences_about_you.csv",
    "Email Addresses.csv", "PhoneNumbers.csv", "Whatsapp Phone Numbers.csv",
    "Registration.csv",
}


def list_files() -> list[str]:
    if not _raw().is_dir():
        raise SystemExit(f"No export found at {_raw()}. Extract the LinkedIn archive to "
                         "data/raw/export_<YYYY-MM-DD>/ or set LINKEDIN_EXPORT.")
    return sorted(str(p.relative_to(_raw())) for p in _raw().rglob("*.csv"))


def _header_index(lines: list[list[str]]) -> int:
    """First row with more than one field (Connections.csv has a Notes preamble)."""
    for i, row in enumerate(lines):
        if len(row) > 1:
            return i
    return 0


def read(name: str) -> pd.DataFrame:
    """Read one export file as strings, skipping any preamble."""
    text = (_raw() / name).read_text(encoding="utf-8-sig", errors="replace")
    rows = list(csv.reader(io.StringIO(text)))
    if not rows:
        return pd.DataFrame()
    hi = _header_index(rows)
    header = rows[hi]
    n = len(header)
    fixed = []
    for r in rows[hi + 1:]:
        if not any(c.strip() for c in r):
            continue
        if len(r) > n:   # unquoted commas (e.g. SearchQueries.csv): fold extras into last column
            r = r[:n - 1] + [",".join(r[n - 1:])]
        elif len(r) < n:
            r = r + [""] * (n - len(r))
        fixed.append(r)
    df = pd.DataFrame(fixed, columns=header, dtype=str)
    keep = [i for i, c in enumerate(header) if c.strip()]
    return df.iloc[:, keep]


def header(name: str, max_lines: int = 20) -> tuple[list[str], int]:
    """(columns, preamble lines) from the first lines only: the rest of the file is never read."""
    lines = []
    with (_raw() / name).open(encoding="utf-8-sig", errors="replace") as f:
        for _ in range(max_lines):
            line = f.readline()
            if not line:
                break
            lines.append(line)
    rows = list(csv.reader(io.StringIO("".join(lines))))
    if not rows:
        return [], 0
    hi = _header_index(rows)
    return [c for c in rows[hi] if c.strip()], hi


def account_header(name: str) -> list[str] | None:
    """Columns of an account file from its first line only; None when that line is not a
    multi-column header (a preamble or a malformed file), so no data row can pass as one."""
    with (_raw() / name).open(encoding="utf-8-sig", errors="replace") as f:
        first = f.readline()
    rows = list(csv.reader(io.StringIO(first)))
    cols = [c for c in rows[0] if c.strip()] if rows else []
    return cols if len(cols) > 1 else None


def preamble_lines(name: str) -> int:
    return header(name)[1]


_PROFILE_RE = re.compile(r"linkedin\.com/(in|pub)/([^/?#\s,]+)", re.I)


def norm_url(url: str) -> str:
    """Normalize a LinkedIn profile URL to 'in/<slug>'; '' if not a profile URL."""
    if not url:
        return ""
    m = _PROFILE_RE.search(url)
    if not m:
        return ""
    return f"in/{m.group(2).strip().lower()}"


def to_dt(s: pd.Series) -> pd.Series:
    return pd.to_datetime(s.where(s.str.strip() != ""), errors="coerce",
                          format="mixed", utc=True)


def full_name(first: str, last: str) -> str:
    return " ".join(p for p in (first.strip(), last.strip()) if p)
