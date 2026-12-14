"""Network: who is in it (companies, roles, seniority), how it grew, how much of it I talk to."""
from __future__ import annotations

import pandas as pd
import streamlit as st

import insights as ins
import ui

TOP_COMPANIES = 25
TOP_WORDS = 25


def render(b: dict) -> None:
    con = b["con"]
    if con.empty:
        ui.skipped("the network", "no connections in this export")
        return
    has_company, has_title = ins.filled(con, "Company"), ins.filled(con, "Position")
    con = ins.with_seniority(con)
    con["Year"] = con["dt"].dt.year

    # ------------------------------------------------ filters
    f = st.columns(3)
    years = con["Year"].dropna().astype(int)
    span = (int(years.min()), int(years.max())) if len(years) else None
    if span and span[0] < span[1]:
        lo, hi = f[0].slider("Connected in", span[0], span[1], span, key="net_years")
        con = con[con["Year"].isna() | con["Year"].between(lo, hi)]
    if has_company:
        pick = f[1].multiselect("Company", ins.top_companies(con, 200).index.tolist(), key="net_companies")
        if pick:
            con = con[con["Company"].isin(pick)]
    if has_title:
        pick = f[2].multiselect("Seniority", con["Seniority"].value_counts().index.tolist(), key="net_seniority")
        if pick:
            con = con[con["Seniority"].isin(pick)]

    talked = b["talked"]
    c = st.columns(4)
    c[0].metric("Connections", len(con))
    c[1].metric("Ever messaged", f"{con['Person'].isin(talked).mean():.0%}" if len(con) else "n/a")
    if has_company:
        c[2].metric("Distinct companies", con.loc[con["Company"].str.strip() != "", "Company"].nunique())
        share = ins.company_concentration(con)
        c[3].metric("At the top 10 companies", f"{share:.0%}" if share is not None else "n/a")

    st.subheader("New connections per year")
    by_year = ins.connections_per_year(con)
    if len(by_year):
        by_year.index = by_year.index.astype(str)
        st.bar_chart(by_year)
    else:
        ui.skipped("the per-year chart", "no connection dates")

    if not has_company and not has_title:
        ui.skipped("companies, roles and seniority",
                   "this export has no company or title for connections (exports made after 2026-12-20)")
        return
    left, right = st.columns(2)
    with left:
        if has_company:
            st.subheader("Top companies")
            ui.hbar(ins.top_companies(con, TOP_COMPANIES))
    with right:
        if has_title:
            st.subheader("Seniority")
            ui.hbar(ins.seniority_counts(con))
    if has_title:
        st.subheader("Most common words in titles")
        ui.hbar(ins.title_words(con, TOP_WORDS))
    if has_company and has_title:
        st.subheader("Seniority at the top companies")
        top = ins.top_companies(con, 10).index
        mix = pd.crosstab(con.loc[con["Company"].isin(top), "Company"], con["Seniority"])
        ui.table(mix.reset_index())
