"""Load the pseudonymized copies (data/derived/pseudo/). Analysis scripts read only these.

Exports differ by account: a file or a column may be missing. load() never fails on
that; has() tells a script whether a section can run, and missing() says what was skipped.
"""
from __future__ import annotations

import pandas as pd

import common as C


def has(*names: str) -> bool:
    return all((C.PSEUDO / n).exists() for n in names)


def load(name: str, cols: tuple[str, ...] | list[str] = ()) -> pd.DataFrame:
    """A pseudo file as strings; an empty frame if absent. Columns in cols always exist."""
    path = C.PSEUDO / name
    df = pd.read_csv(path, dtype=str, keep_default_na=False) if path.exists() else pd.DataFrame()
    for c in cols:
        if c not in df:   # an absent column reads as empty strings, never as NaN
            df[c] = pd.Series([""] * len(df), index=df.index, dtype=str)
    return df


def load_glob(pattern: str, cols: tuple[str, ...] | list[str] = ()) -> pd.DataFrame:
    """All pseudo files matching pattern (e.g. 'Jobs/Saved Jobs*.csv'), concatenated."""
    parts = [load(str(p.relative_to(C.PSEUDO)), cols) for p in sorted(C.PSEUDO.glob(pattern))]
    return pd.concat(parts, ignore_index=True) if parts else _empty(cols)


def _empty(cols) -> pd.DataFrame:
    return pd.DataFrame({c: pd.Series(dtype=str) for c in cols})


def missing(*names: str) -> list[str]:
    """Report lines for a section skipped because its files are not in this export."""
    gone = [n for n in names if not (C.PSEUDO / n).exists()]
    return [f"- Skipped: not in this export ({', '.join(f'`{n}`' for n in gone)}).", ""]
