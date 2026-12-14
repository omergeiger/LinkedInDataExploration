"""Job search: what I searched for, saved and applied to, and who I know at those companies."""
from __future__ import annotations

import pandas as pd
import streamlit as st

import insights as ins
import names
import ui

TOP_QUERIES = 25
TOP_UNTOUCHED = 10
PREFS = ["Job Titles", "Locations", "Industries", "Dream Companies", "Preferred Job Types",
         "Open To Recruiters", "Job Seeking Urgency Level"]


def render(b: dict) -> None:
    sj, ap, s, tg = b["sj"], b["ap"], b["searches"], b["targets"]
    c = st.columns(4)
    c[0].metric("Saved jobs", len(sj))
    c[1].metric("Applied on LinkedIn", len(ap), help="Applications made outside LinkedIn are not in the export.")
    c[2].metric("Searches", len(s) if s is not None else "n/a", help="LinkedIn keeps only recent searches.")
    t = tg["table"]
    c[3].metric("Target companies with a warm contact", f"{(t['Messaged'] > 0).sum()} of {len(t)}" if len(t) else "n/a")

    if b["job_prefs"]:
        with st.expander("My job seeker preferences"):
            for k in [k for k in PREFS if k in b["job_prefs"]]:
                st.markdown(f"**{k}**: {b['job_prefs'][k]}")

    # ------------------------------------------------ targets
    st.subheader("Target companies and who I know there")
    if tg["no_company"]:
        ui.skipped("matching companies to connections",
                   "this export has no company for connections (exports made after 2026-12-20)")
    elif tg["no_jobs"]:
        ui.skipped("target companies", "no saved jobs or applications")
    else:
        if tg["since"] is None:
            ui.skipped("target companies", "no saved job or application has a date")
        elif t.empty:
            ui.skipped("target companies", f"no saved job or application from {tg['since']:%Y-%m-%d} "
                       f"to {tg['latest']:%Y-%m-%d} names a company")
        else:
            st.caption(f"Companies with a saved job or an application from {tg['since']:%Y-%m-%d} to "
                       f"{tg['latest']:%Y-%m-%d}. 'Messaged': connections there I've had any conversation "
                       "with. Companies are matched by exact name.")
            shown = t.assign(**{"Codes (messaged)": t["Codes (messaged)"].map(
                lambda s: " ".join(names.label(x) for x in s.split()))})
            ui.table(shown.rename(columns={"Codes (messaged)": "People I've messaged there"}))
        st.markdown("**Companies where I know many people but didn't save a job, apply or search**")
        st.caption("Over the whole export, not only the window above.")
        u = tg["untouched"].head(TOP_UNTOUCHED)
        if len(u):
            ui.table(pd.DataFrame({"Company": u.index, "Connections": u.values}))
        else:
            st.write("None.")

    # ------------------------------------------------ saved and applied
    st.subheader("Saved jobs and applications per year")
    if sj.empty and ap.empty:
        ui.skipped("saved jobs and applications", "none in this export")
    else:
        years = ins.saved_and_applied_per_year(sj, ap)
        years.index = years.index.astype(str)
        st.bar_chart(years, stack=False)
        if len(ap):
            st.markdown("**Applications through LinkedIn**")
            ui.table(pd.DataFrame({"Date": ui.day(ap["dt"]), "Company": ap["Company Name"],
                                   "Title": ap["Job Title"]}).sort_values("Date", ascending=False))
        if len(sj):
            st.markdown("**Words in saved job titles**")
            ui.hbar(ins.word_counts(sj["Job Title"], r"[^\W\d_]+", ins.TITLE_STOP))

    # ------------------------------------------------ searches
    st.subheader("Searches")
    if s is None or s.empty:
        ui.skipped("searches", "none in this export")
        return
    st.caption(f"Searches for a person (a code only): {s['person'].mean():.0%}.")
    dated = s["dt"].dropna()
    if len(dated):
        st.bar_chart(ui.monthly(dated.dt.to_period("M").value_counts().sort_index()))
    q = s.loc[~s["person"], "query"].str.lower().value_counts().head(TOP_QUERIES)
    st.markdown("**Top queries** (searches for a person left out)")
    ui.table(pd.DataFrame({"Query": q.index, "Times": q.values}))
