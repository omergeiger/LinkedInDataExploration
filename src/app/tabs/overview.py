"""Overview: the state of my network and the few things worth doing now."""
from __future__ import annotations

import pandas as pd
import streamlit as st

import insights as ins
import names
import ui

ACT_NOW_ROWS = 5           # rows per "act now" list
CLOSEST = 15               # with no dormant strong ties: the closest ties by messages, quietest first
TIMELINE = ["New connections", "Messages sent", "Messages received", "Posts (Shares)", "Comments"]


def render(b: dict) -> None:
    th = ui.thresholds()
    con, one = b["con"], b["one"]
    ties = ui.ties(b, th)
    since = b["end"] - pd.Timedelta(days=th["recent_days"])
    wait = ins.waiting_on_me(one, since) if one is not None else pd.DataFrame()
    tg = b["targets"]["table"]

    st.caption(f"Data up to {b['end']:%Y-%m-%d}. 'Recent' means the last {th['recent_days']} days before that; "
               "thresholds are in the sidebar.")

    # ------------------------------------------------ key numbers
    c = st.columns(5)
    dated = con["dt"].dropna()
    new = int((dated >= dated.max() - pd.Timedelta(days=365)).sum()) if len(dated) else None
    c[0].metric("Connections", len(con), f"+{new} in the last 12 months" if new is not None else None,
                delta_color="off")
    if len(con):
        sets = ins.interaction_sets(b["conn"], set(b["counterpart"]), set(b["er"]["Endorser"]),
                                    set(b["eg"]["Endorsee"]))
        engaged = set().union(*sets.values())
        c[1].metric("Ever interacted with", f"{len(engaged) / len(con):.0%}",
                    f"{len(engaged)} connections", delta_color="off",
                    help="Messaged, endorsed me or endorsed by me.")
    c[2].metric("Waiting on me", len(wait) if one is not None else "n/a",
                help="Conversations where the other person wrote last (mass mail left out).")
    c[3].metric("Dormant strong ties", len(ties["dormant"]) if b["cv"] is not None else "n/a",
                help=f"{th['strong_min']}+ messages one-to-one, silent for over {th['dormant_years']} years.")
    if len(tg):
        c[4].metric("Target companies with a warm contact", f"{(tg['Messaged'] > 0).sum()} of {len(tg)}",
                    help="Companies with saved jobs in the current search where I know someone I've messaged.")
    else:
        c[4].metric("Target companies with a warm contact", "n/a")

    # ------------------------------------------------ act now
    st.subheader("Act now")
    a, r, w = st.columns(3)
    with a:
        st.markdown("**Reply to**")
        if one is None:
            ui.skipped("replies", "no messages in this export")
        else:
            ui.table(pd.DataFrame({
                "Person": names.labels(wait["other"]), "Last": ui.day(wait["last"]),
                "Their last message": wait["last_text"].map(lambda x: ui.preview(x, 80)),
            }).head(ACT_NOW_ROWS))
    with r:
        st.markdown("**Get back in touch with**")
        if b["cv"] is None:
            ui.skipped("ties", "no messages in this export")
        else:
            d = ties["dormant"].sort_values("messages", ascending=False).head(ACT_NOW_ROWS)
            if d.empty:
                st.caption(f"No dormant strong ties. My {CLOSEST} closest ties, longest silence first:")
                d = (ties["t"].sort_values("messages", ascending=False).head(CLOSEST)
                     .sort_values("years_silent", ascending=False).head(ACT_NOW_ROWS))
            ui.table(pd.DataFrame({"Person": names.labels(pd.Series(d.index, index=d.index)),
                                   "Messages": d["messages"], "Last": ui.day(d["last"])}))
    with w:
        st.markdown("**Ask for an intro at**")
        if b["targets"]["no_company"]:
            ui.skipped("warm intros", "no company for connections in this export")
        elif tg.empty:
            ui.skipped("warm intros", "no dated saved job or application names a company")
        else:
            warm = tg[tg["Connections"] > 0].sort_values(["Messaged", "Connections"], ascending=False)
            ui.table(warm[["Company", "Connections", "Messaged", "Saved jobs", "Applied"]].head(ACT_NOW_ROWS))

    # ------------------------------------------------ timeline
    st.subheader("Network and activity per month")
    series = dict(b["activity"])
    if len(dated):
        series["New connections"] = dated.dt.tz_convert(None).dt.to_period("M").value_counts().sort_index()
    shown = [k for k in TIMELINE if k in series]
    if shown:
        pick = st.multiselect("Series", list(series), default=shown, key="overview_series")
        if pick:
            frame = pd.DataFrame({k: ui.monthly(series[k]) for k in pick}).fillna(0)
            st.line_chart(frame)
    else:
        ui.skipped("the timeline", "no dated activity in this export")

    # ------------------------------------------------ data health
    st.subheader("About this data")
    notes = []
    if not ins.filled(con, "Company"):
        notes.append("No company or title for connections (exports made after 2026-12-20 have none): "
                     "company and seniority insights are skipped.")
    gone = [k for k, ok in b["present"].items() if not ok]
    if gone:
        notes.append("Not in this export: " + ", ".join(gone) + ".")
    if b["unknown"]:
        notes.append(f"Conversations with a sender LinkedIn did not name, left out of people counts: {b['unknown']}.")
    for line in b["leak_report"].splitlines():
        if line.startswith("- People in the code table:"):
            notes.append(line[2:])
    for n in notes or ["Every file the app uses is present."]:
        st.markdown(f"- {n}")
