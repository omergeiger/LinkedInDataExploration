"""Data & privacy: what this export holds, how complete it is, and how well names were removed.

Shows only what the pipeline's own reports say (counts, LinkedIn's file and column names).
"""
from __future__ import annotations

import pandas as pd
import streamlit as st

import insights as ins
import ui

LEFT = ["Email left", "Phone left", "Full name left"]   # leak report columns that should be 0


def render(b: dict) -> None:
    con = b["con"]

    # ------------------------------------------------ export
    st.subheader("This export")
    post = not ins.filled(con, "Company") and not ins.filled(con, "Position")
    st.markdown(
        f"- Data up to **{b['end']:%Y-%m-%d}**.\n"
        + ("- **After the 2026-12-20 cutoff** (or company and title withheld): connections have no "
           "company, title or email, so company and seniority insights are skipped.\n" if post else
           "- **Made before the 2026-12-20 cutoff**: connections carry company and title. Exports made "
           "after the cutoff leave these out, so keep this one: it can't be downloaded again.\n"))
    present = pd.DataFrame({"Data": list(b["present"]), "In this export": [
        "yes" if ok else "no" for ok in b["present"].values()]})
    ui.table(present)

    # ------------------------------------------------ name removal
    st.subheader("How well names were removed")
    leak = b["leak_report"]
    if not leak:
        ui.skipped("the leak report", "not in this output folder")
    else:
        for line in leak.splitlines():
            if line.startswith("- ") and ":" in line and not line.startswith("- *"):
                st.markdown(line)
        tables = ins.md_tables(leak)
        if tables:
            t = tables[0][1]
            cols = [c for c in LEFT if c in t]
            bad = t[t[cols].apply(pd.to_numeric, errors="coerce").fillna(0).gt(0).any(axis=1)] if cols else t.iloc[0:0]
            if bad.empty:
                st.success(f"No email, phone or full name left in any of the {len(t)} checked columns.")
            else:
                st.error("Some columns still hold an email, phone or full name: check these.")
                ui.table(bad)
        st.caption("For the full check, read the private review sample yourself: "
                   "`private/review_sample.md` and `private/replaced_words.csv`.")

    # ------------------------------------------------ completeness
    st.subheader("Files, rows and fill rates")
    tables = ins.md_tables(b["stats"])
    if not tables:
        ui.skipped("the data model stats", "not in this output folder")
        return
    files = tables[0][1]
    ui.table(files, height=320)
    fills = {h: df for h, df in tables if list(df.columns) == ["Column", "Filled"]}
    if fills:
        pick = st.selectbox("Fill rates for", list(fills), key="privacy_fill_file")
        ui.table(fills[pick])
    joins = [df for h, df in tables if h.startswith("Join coverage")]
    if joins:
        st.markdown("**How the files join to connections (by profile URL)**")
        ui.table(joins[0])
