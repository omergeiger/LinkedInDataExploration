"""Small display helpers shared by the tabs."""
from __future__ import annotations

import altair as alt
import pandas as pd
import streamlit as st

import insights as ins
import messages as M
import names


def skipped(what: str, why: str) -> None:
    st.caption(f"Skipped: {what} ({why}).")


def table(df: pd.DataFrame, height: int | None = None) -> None:
    if df.empty:
        st.caption("None.")
        return
    kw = {"height": height} if height else {}
    st.dataframe(df, hide_index=True, width="stretch", **kw)


def hbar(s: pd.Series, value: str = "Count") -> None:
    """Horizontal bars, largest first (labels are categories, never people)."""
    if s.empty:
        st.caption("None.")
        return
    df = pd.DataFrame({"label": s.index.astype(str), value: s.values})
    st.altair_chart(alt.Chart(df).mark_bar().encode(
        x=alt.X(f"{value}:Q", title=value), y=alt.Y("label:N", sort="-x", title=None),
        tooltip=["label", value]))


def day(s: pd.Series) -> pd.Series:
    return s.dt.strftime("%Y-%m-%d")


def preview(text: str, n: int = M.PREVIEW) -> str:
    return names.in_text(M.preview(text, n))


def monthly(series: pd.Series) -> pd.Series:
    """A Period-indexed monthly series as a gap-free, timestamp-indexed one (for charts)."""
    idx = pd.period_range(series.index.min(), series.index.max(), freq="M")
    s = series.reindex(idx, fill_value=0)
    s.index = idx.to_timestamp()
    return s


def thresholds() -> dict:
    """The sidebar's analysis thresholds (defaults: the named constants in insights.py)."""
    return {
        "recent_days": st.session_state.get("recent_days", ins.RECENT_DAYS),
        "strong_min": st.session_state.get("strong_min", ins.STRONG_TIE_MIN_MSGS),
        "dormant_years": st.session_state.get("dormant_years", ins.DORMANT_YEARS),
        "active_days": st.session_state.get("active_days", ins.ACTIVE_DAYS),
    }


def threshold_controls() -> None:
    with st.expander("Thresholds"):
        st.slider("Recent: days back from the last message", 30, 730, ins.RECENT_DAYS, 30, key="recent_days",
                  help="Window for 'waiting on me' and 'unanswered'.")
        st.slider("Strong tie: messages one-to-one", 2, 100, ins.STRONG_TIE_MIN_MSGS, key="strong_min")
        st.slider("Dormant: years without a message", 0.5, 10.0, float(ins.DORMANT_YEARS), 0.5,
                  key="dormant_years")
        st.slider("Active: days since the last message", 30, 1095, ins.ACTIVE_DAYS, 15, key="active_days")


def ties(b: dict, th: dict) -> dict:
    """Tie tables for the current thresholds; empty frames when there are no messages."""
    if b["cv"] is None:
        empty = pd.DataFrame()
        return {"t": empty, "strong": empty, "dormant": empty, "active": empty}
    t = ins.tie_table(b["cv"], b["end"], b["conn"], th["active_days"])
    strong = ins.strong_ties(t, th["strong_min"])
    return {"t": t, "strong": strong, "dormant": ins.dormant_ties(strong, th["dormant_years"]),
            "active": ins.active_ties(t)}


def tie_rows(df: pd.DataFrame) -> pd.DataFrame:
    return pd.DataFrame({
        "Person": names.labels(pd.Series(df.index, index=df.index)), "Messages": df["messages"],
        "Conversations": df["conversations"], "First": day(df["first"]), "Last": day(df["last"]),
        "Years silent": df["years_silent"], "Connection": df["connection"].map({True: "yes", False: "no"}),
    })
