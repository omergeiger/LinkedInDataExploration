"""Conversation model over the pseudonymized messages (data/derived/pseudo/messages.csv).

People are codes; ME is the account owner. Codes that stand for no one in particular
("" and [NAME]) are left out of participants.
"""
from __future__ import annotations

import re

import pandas as pd

import common as C
from pseudo import load

NOT_A_PERSON = {"", "ME", "[NAME]"}


def is_unknown(code: str) -> bool:
    """A sender LinkedIn did not name: coded per conversation (U + hash) by pseudonymize."""
    return code.startswith("U")


SPONSORED_TITLE = "Sponsored Conversation"   # LinkedIn's title for paid InMail
PREVIEW = 160                                # characters of message text shown in reports
LETTER = re.compile(r"[^\W\d_]", re.U)


def load_messages() -> pd.DataFrame:
    """Messages sorted by time, with a naive UTC 'dt' column; empty if the export has none."""
    m = load("messages.csv", ["CONVERSATION ID", "CONVERSATION TITLE", "FROM", "TO", "DATE",
                              "CONTENT", "FOLDER"])
    m["dt"] = C.to_dt(m["DATE"]).dt.tz_convert(None)
    return m[m["dt"].notna()].sort_values("dt", kind="stable").reset_index(drop=True)


def preview(text: str, n: int = PREVIEW) -> str:
    t = " ".join(str(text).split())
    return t if len(t) <= n else t[:n - 1] + "…"


def has_words(text: str) -> bool:
    """False for empty, emoji-only or punctuation-only messages."""
    return bool(LETTER.search(str(text)))


def _people(frm: pd.Series, to: pd.Series) -> set[str]:
    out = set(frm)
    for t in to:
        out |= set(t.split(";"))
    return out - NOT_A_PERSON


def conversations(m: pd.DataFrame) -> pd.DataFrame:
    """One row per conversation."""
    rows = []
    for cid, d in m.groupby("CONVERSATION ID", sort=False):
        people = _people(d["FROM"], d["TO"])
        mine = d["FROM"] == "ME"
        rows.append({
            "cid": cid, "n": len(d), "people": frozenset(people), "group": len(people) > 1,
            "other": next(iter(people)) if len(people) == 1 else "",
            "starter": d["FROM"].iloc[0], "last_sender": d["FROM"].iloc[-1],
            "first": d["dt"].iloc[0], "last": d["dt"].iloc[-1],
            "me_sent": int(mine.sum()), "them_sent": int((~mine).sum()),
            "sponsored": (d["CONVERSATION TITLE"] == SPONSORED_TITLE).any(),
            "first_text": d["CONTENT"].iloc[0], "last_text": d["CONTENT"].iloc[-1],
        })
    cols = ["cid", "n", "people", "group", "other", "starter", "last_sender", "first", "last",
            "me_sent", "them_sent", "sponsored", "first_text", "last_text"]
    cv = pd.DataFrame(rows, columns=cols)
    cv["i_started"] = cv["starter"] == "ME"
    cv["answered"] = (cv["them_sent"] > 0) & (cv["me_sent"] > 0)
    return cv


def reply_gaps(m: pd.DataFrame) -> pd.DataFrame:
    """Each change of sender within a conversation: who replied and after how many hours."""
    rows = []
    for _, d in m.groupby("CONVERSATION ID", sort=False):
        frm, dt = d["FROM"].tolist(), d["dt"].tolist()
        for i in range(1, len(d)):
            if frm[i] != frm[i - 1]:
                rows.append({"replier": "ME" if frm[i] == "ME" else "THEM",
                             "hours": (dt[i] - dt[i - 1]).total_seconds() / 3600, "year": dt[i].year})
    return pd.DataFrame(rows, columns=["replier", "hours", "year"])


def is_bulk(r, conn: set[str]) -> bool:
    """Mass mail: sponsored, from a sender LinkedIn did not name, or one message from a
    non-connection that I never answered."""
    return (bool(r["sponsored"]) or is_unknown(r["other"])
            or (r["other"] not in conn and r["them_sent"] == 1 and r["me_sent"] == 0))


def ties(cv: pd.DataFrame, conn: set[str]) -> pd.DataFrame:
    """Per person, over one-to-one conversations without mass mail (is_bulk): messages,
    conversations, first, last."""
    one = cv[(~cv["group"]) & (cv["other"] != "")]
    one = one[~one.apply(is_bulk, axis=1, conn=conn)] if len(one) else one
    if one.empty:
        return pd.DataFrame(columns=["messages", "conversations", "first", "last"])
    return one.groupby("other").agg(messages=("n", "sum"), conversations=("cid", "size"),
                                    first=("first", "min"), last=("last", "max"))


def export_end(m: pd.DataFrame) -> pd.Timestamp:
    """'Now' for this export: its last message, so results don't depend on the day of the run."""
    return m["dt"].max() if len(m) else pd.Timestamp.now()
