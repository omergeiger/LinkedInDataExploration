"""Relationships: strong, dormant and active ties, who starts conversations, endorsements."""
from __future__ import annotations

import pandas as pd
import streamlit as st

import insights as ins
import messages as M
import names
import ui

MAX_ROWS = 50


def render(b: dict) -> None:
    th = ui.thresholds()
    if b["cv"] is None:
        ui.skipped("ties", "no dated messages in this export")
    else:
        _ties(b, th)
    _endorsements(b)


def _ties(b: dict, th: dict) -> None:
    ties = ui.ties(b, th)
    t, strong, dormant, active = ties["t"], ties["strong"], ties["dormant"], ties["active"]
    st.caption(f"One-to-one, non-sponsored conversations up to {b['end']:%Y-%m-%d}. Strong tie: "
               f"{th['strong_min']}+ messages. Dormant: silent for over {th['dormant_years']} years. "
               f"Active: a message within {th['active_days']} days. Change these in the sidebar.")
    c = st.columns(4)
    c[0].metric("People I wrote with", len(t))
    c[1].metric("Strong ties", len(strong))
    c[2].metric("Dormant strong ties", len(dormant))
    c[3].metric("Active ties", len(active))

    st.subheader("Dormant strong ties")
    st.caption("Candidates to get back in touch with.")
    ui.table(ui.tie_rows(dormant.head(MAX_ROWS)))

    st.subheader("Most active ties now")
    ui.table(ui.tie_rows(active.head(MAX_ROWS)))

    st.subheader("Who starts conversations")
    by = ins.reply_rates(b["one"])
    if len(by):
        starts = pd.DataFrame({"I started": by["i_started"], "They started": by["conversations"] - by["i_started"]})
        starts.index = starts.index.astype(int).astype(str)
        st.caption("One-to-one conversations without mass mail, by the year they started.")
        st.bar_chart(starts)

    st.subheader("Connections I ever messaged, by year connected")
    share = ins.cohort_messaged(b["con"], b["conn"], b["talked"])
    if share.empty:
        ui.skipped("the cohorts", "no connection dates in this export")
    else:
        chart = share.set_index(share["Connected in"].astype(str))["Ever messaged"]
        st.bar_chart(chart, y_label="Share ever messaged")


def _endorsements(b: dict) -> None:
    st.subheader("Endorsements")
    er, eg = b["er"], b["eg"]
    if er.empty and eg.empty:
        ui.skipped("endorsements", "none in this export")
        return
    them, me = set(er["Endorser"]) - M.NOT_A_PERSON, set(eg["Endorsee"]) - M.NOT_A_PERSON
    c = st.columns(3)
    c[0].metric("Mutual", len(them & me), help="People who endorsed me and whom I endorsed.")
    c[1].metric("Endorsed me, not returned", len(them - me))
    c[2].metric("I endorsed, not returned", len(me - them))
    owed = pd.Series(sorted(them - me))
    if len(owed):
        st.caption("Endorsed me, and I haven't endorsed them back:")
        counts = er[er["Endorser"].isin(owed)].groupby("Endorser")["Skill Name"].agg(
            lambda s: ", ".join(sorted(set(s))))
        ui.table(pd.DataFrame({"Person": names.labels(pd.Series(counts.index)), "Skills": counts.values}))
