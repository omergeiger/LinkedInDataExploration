"""Presence: how visible and consistent I am, which skills others back me on, and how LinkedIn sees me."""
from __future__ import annotations

import pandas as pd
import streamlit as st

import insights as ins
import ui

OWN = ["Posts (Shares)", "Comments", "Reactions"]   # my public activity (labels in insights.ACTIVITY)
WINDOW_MONTHS = 12


def render(b: dict) -> None:
    act = {k: v for k, v in b["activity"].items() if k in OWN}

    # ------------------------------------------------ activity
    st.subheader("Posting, commenting and reacting")
    if not act:
        ui.skipped("activity", "no posts, comments or reactions in this export")
    else:
        c = st.columns(len(act))
        for col, (label, s) in zip(c, act.items()):
            n = ins.active_months(s, b["end"], WINDOW_MONTHS)
            col.metric(label, int(s.sum()), f"active {n} of the last {WINDOW_MONTHS} months", delta_color="off")
        frame = pd.DataFrame({k: ui.monthly(v) for k, v in act.items()}).fillna(0)
        st.bar_chart(frame)
        st.caption("LinkedIn keeps some activity only for a limited time: a series may start late "
                   "because of that, not because I was quiet.")

    # ------------------------------------------------ skills
    st.subheader("Skills I list vs skills others endorse")
    sk = b["skills"]
    if sk.empty:
        ui.skipped("skills", "no skills or endorsements in this export")
    else:
        c = st.columns(3)
        c[0].metric("Listed, endorsed", int((sk["Listed"] & (sk["Endorsements"] > 0)).sum()))
        c[1].metric("Listed, never endorsed", int((sk["Listed"] & (sk["Endorsements"] == 0)).sum()),
                    help="Skills on my profile nobody has backed yet.")
        c[2].metric("Endorsed, not listed", int((~sk["Listed"] & (sk["Endorsements"] > 0)).sum()),
                    help="Others see these in me; my profile doesn't list them.")
        ui.table(sk.assign(Listed=sk["Listed"].map({True: "yes", False: "no"})))

    # ------------------------------------------------ how LinkedIn sees me
    st.subheader("How LinkedIn sees me")
    topics = b["topics"]
    if topics.empty:
        ui.skipped("inferred topics", "not in this export")
    else:
        st.markdown("**Topics LinkedIn infers about me**")
        ui.table(topics[["Topic", "Value", "ScoreType", "Type"]])
    fl = b["follows"]
    c = st.columns(4)
    for col, (k, df) in zip(c, fl.items()):
        col.metric(f"{k} I follow", len(df))
    c[3].metric("Ads clicked", int(b["ads"].sum()))
    if len(fl["Hashtags"]):
        st.markdown("**Hashtags I follow**")
        st.write(", ".join(sorted(fl["Hashtags"]["HashTag"].str.strip().replace("", pd.NA).dropna())))
    if len(fl["Companies"]):
        st.markdown("**Companies I follow**")
        st.write(", ".join(sorted(fl["Companies"]["Organization"].str.strip().replace("", pd.NA).dropna())))
