"""The app: a local presentation layer over the derived LinkedIn data.

Run: ./run.sh --app-only [--mock]   (./run.sh --app runs the pipeline first)

Reads data/derived/ (or $LINKEDIN_DERIVED): the pseudonymized copies through
src/lib/insights.py, and the private code table only while the owner turns on
"Show real names" (src/app/names.py). Served on 127.0.0.1 only, usage statistics
off (.streamlit/config.toml); never deployed. See CLAUDE.md, "Streamlit app".
"""
from __future__ import annotations

import sys
from pathlib import Path

APP = Path(__file__).resolve().parent
for p in (str(APP.parent / "lib"), str(APP)):
    if p not in sys.path:
        sys.path.insert(0, p)

import streamlit as st  # noqa: E402

import bundle  # noqa: E402
import common as C  # noqa: E402
import names  # noqa: E402
import ui  # noqa: E402
from tabs import inbox, jobs, network, overview, presence, privacy, relationships  # noqa: E402

TABS = [
    ("Overview", overview.render),
    ("Network", network.render),
    ("Relationships", relationships.render),
    ("Inbox", inbox.render),
    ("Job search", jobs.render),
    ("Presence", presence.render),
    ("Data & privacy", privacy.render),
]

st.set_page_config(page_title="LinkedIn export", layout="wide")

if not C.PSEUDO.is_dir():
    st.title("LinkedIn export")
    st.warning("No pseudonymized data in this output folder yet. Run `./run.sh` (or `./run.sh --mock` "
               "for the invented mock account) first.")
    st.stop()

with st.sidebar:
    st.header("LinkedIn export")
    mock = C.DERIVED.resolve() == (C.REPO / "data_mock/derived").resolve()
    st.caption("The invented mock account." if mock else "Your export, pseudonymized: people are codes.")
    names.toggle()
    ui.threshold_controls()
    st.caption("Local only: served on this machine, nothing sent anywhere.")

b = bundle.load()
for tab, (title, render) in zip(st.tabs([t for t, _ in TABS]), TABS):
    with tab:
        render(b)
