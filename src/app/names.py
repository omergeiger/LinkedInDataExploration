"""Real names in the app, for the owner only: the sidebar's "Show real names" toggle.

The only app code that reads the code table (private/code_table.csv in the output
folder), and only while the toggle is on. Off by default and never saved: a restart
or a new browser tab starts with codes. The names live in this browser session's
memory only and are dropped when the toggle goes off. Claude never runs the app on
real data; the checks run it on mocks, where every name is invented.

Every tab shows a person through label() (or labels() / in_text()), so this is the
single place to audit.
"""
from __future__ import annotations

import re

import pandas as pd
import streamlit as st

import common as C

KEY = "show_real_names"
_CACHE = "_real_names"
CODE = re.compile(r"\bP\d{4}\b")


def toggle() -> None:
    """The sidebar control and, while it is on, a warning."""
    st.toggle("Show real names", key=KEY, value=False,
              help="Only for you, on this machine: reads the private code table. Off again on restart.")
    if on():
        if _names():
            st.warning("Real names are shown. Don't share or screenshot this page.")
        else:
            st.info("No code table in this output folder: codes stay.")


def on() -> bool:
    return bool(st.session_state.get(KEY, False))


def _names() -> dict[str, str]:
    if not on():
        st.session_state.pop(_CACHE, None)
        return {}
    path = C.PRIVATE / "code_table.csv"
    if not path.exists():
        return {}
    stamp = path.stat().st_mtime
    cached = st.session_state.get(_CACHE)
    if cached is None or cached[0] != stamp:
        df = pd.read_csv(path, dtype=str, keep_default_na=False)
        if not {"code", "name"} <= set(df.columns):
            return {}
        cached = (stamp, dict(zip(df["code"], df["name"])))
        st.session_state[_CACHE] = cached
    return cached[1]


def label(code: str) -> str:
    """A person as shown: the code, or 'Name (P0042)' while names are on."""
    name = _names().get(code, "")
    return f"{name} ({code})" if name else code


def labels(codes: pd.Series) -> pd.Series:
    names = _names()
    if not names:
        return codes
    return codes.map(lambda c: f"{names[c]} ({c})" if names.get(c) else c)


def in_text(text: str) -> str:
    """Codes inside free text (message previews) as names while names are on."""
    names = _names()
    if not names:
        return text
    return CODE.sub(lambda mt: names.get(mt.group(0)) or mt.group(0), text)
