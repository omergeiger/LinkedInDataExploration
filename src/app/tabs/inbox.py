"""Inbox: what's waiting on me, who got no answer, and how replies go."""
from __future__ import annotations

import pandas as pd
import streamlit as st

import insights as ins
import messages as M
import names
import ui

MAX_ROWS = 100


def render(b: dict) -> None:
    one, m = b["one"], b["m"]
    if one is None:
        ui.skipped("the inbox", "no dated messages in this export")
        return
    th = ui.thresholds()
    since = b["end"] - pd.Timedelta(days=th["recent_days"])
    wait = ins.waiting_on_me(one, since)
    personal, bulk = ins.unanswered(one, since)
    st.caption(f"Messages up to {b['end']:%Y-%m-%d}; recent means since {since:%Y-%m-%d}. "
               f"One-to-one conversations: {len(one)} of {len(b['cv'])}.")

    c = st.columns(3)
    c[0].metric("Waiting on me", len(wait))
    c[1].metric("Unanswered, personal", len(personal))
    c[2].metric("Unanswered, mass mail", len(bulk), f"{int(bulk['sponsored'].sum())} sponsored",
                delta_color="off")

    st.subheader("Waiting on me")
    st.caption("The other person wrote last, in a conversation I took part in. Emoji-only endings and mass mail "
               "left out. 'Asks': a question in their last message.")
    ui.table(pd.DataFrame({
        "Last": ui.day(wait["last"]), "Person": names.labels(wait["other"]), "Connection": wait["connection"],
        "Messages": wait["n"], "Asks": wait["asks"], "Their last message": wait["last_text"].map(ui.preview),
    }).head(MAX_ROWS))

    st.subheader("Unanswered, personal")
    st.caption("People who wrote first and got no reply, leaving out mass mail "
               "(sponsored, unnamed sender, or one message from a non-connection).")
    ui.table(pd.DataFrame({
        "Last": ui.day(personal["last"]), "Person": names.labels(personal["other"]),
        "Connection": personal["connection"], "Messages": personal["n"],
        "First message": personal["first_text"].map(ui.preview),
    }).head(MAX_ROWS))

    st.subheader("Reply patterns")
    by = ins.reply_rates(one)
    if by.empty:
        st.caption("None.")
    else:
        rates = pd.DataFrame({"They replied to me": by["they_replied"], "I replied to them": by["i_replied"]})
        rates.index = rates.index.astype(int).astype(str)
        st.caption("Share of one-to-one conversations (mass mail left out) that got an answer, "
                   "by the year they started.")
        st.bar_chart(rates, stack=False)
        gaps = ins.reply_hours(m, one)
        if len(gaps):
            med = gaps.groupby("replier")["hours"].median()
            c = st.columns(2)
            c[0].metric("My median reply time", f"{med.get('ME', float('nan')):.1f} h")
            c[1].metric("Their median reply time", f"{med.get('THEM', float('nan')):.1f} h")

    st.subheader("Read a conversation")
    recent = one[one["last"] >= since].sort_values("last", ascending=False)
    if recent.empty:
        st.caption("No recent one-to-one conversations.")
        return
    options = recent["cid"].tolist()
    shown = {r.cid: f"{r.last:%Y-%m-%d} · {names.label(r.other)} · {r.n} message{'s' * (r.n != 1)}"
             for r in recent.itertuples()}
    cid = st.selectbox("Conversation", options, format_func=shown.get, key="inbox_conversation")
    thread = m[m["CONVERSATION ID"] == cid]
    for r in thread.itertuples():
        who = "Me" if r.FROM == "ME" else names.label(r.FROM)
        st.markdown(f"**{who}** · {r.dt:%Y-%m-%d %H:%M}")
        st.text(names.in_text(str(r.CONTENT)) if M.has_words(r.CONTENT) else str(r.CONTENT))
