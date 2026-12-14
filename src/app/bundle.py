"""Everything the app shows, loaded once per pipeline run and cached in memory.

All numbers come from src/lib/insights.py over the pseudonymized copies
(data/derived/pseudo/ or $LINKEDIN_DERIVED/pseudo/). People are codes here;
names.py turns them into names for the owner only. Any file may be missing:
each entry is then empty (or None) and the tabs say what they skip.
"""
from __future__ import annotations

import pandas as pd
import streamlit as st

import common as C
import insights as ins
import messages as M
from pseudo import has

# Files whose absence changes what the app can show: label, file name pattern
KEY_FILES = [
    ("Connections", "Connections.csv"),
    ("Messages", "messages.csv"),
    ("Posts", "Shares.csv"),
    ("Comments", "Comments.csv"),
    ("Reactions", "Reactions.csv"),
    ("Searches", "SearchQueries.csv"),
    ("Invitations", "Invitations.csv"),
    ("Endorsements received", "Endorsement_Received_Info.csv"),
    ("Endorsements given", "Endorsement_Given_Info.csv"),
    ("Saved jobs", "Jobs/Saved Jobs*.csv"),
    ("Job applications", "Jobs/Job Applications*.csv"),
]


def _stamp() -> float:
    """Changes whenever the pipeline rewrites the pseudo copies, so the cache refreshes."""
    return max((p.stat().st_mtime for p in C.PSEUDO.rglob("*") if p.is_file()), default=0.0)


def load() -> dict:
    return _load(str(C.DERIVED), _stamp())


@st.cache_data(show_spinner="Loading the export ...", max_entries=2)
def _load(derived: str, stamp: float) -> dict:
    con = ins.connections()
    conn = ins.conn_codes(con)
    b: dict = {"con": con, "conn": conn, "present": {label: any(C.PSEUDO.glob(f)) for label, f in KEY_FILES}}

    # messages and conversations
    m = M.load_messages() if has("messages.csv") else None
    if m is not None and len(m):
        cv = M.conversations(m)
        end = M.export_end(m)
        msgs = ins.message_rows()
        counterpart, unknown = ins.counterparts(msgs)
        b.update(m=m, cv=cv, one=ins.one_to_one(cv, conn),
                 talked=ins.talked_with(cv), counterpart=dict(counterpart), unknown=len(unknown))
    else:
        b.update(m=None, cv=None, one=None, talked=set(), counterpart={}, unknown=0)
        dated = con["dt"].dropna()
        end = dated.max().tz_convert(None) if len(dated) else pd.Timestamp.now().normalize()
    b["end"] = end

    # activity, invitations, endorsements
    b["activity"] = ins.activity_monthly()
    b["yearly"] = ins.yearly_activity(con)
    b["inv"] = ins.invitations()
    b["er"], b["eg"] = ins.endorsements()

    # jobs and searches
    sj, ap, cf = ins.saved_jobs(), ins.applications(), ins.company_follows()
    s = ins.searches() if has("SearchQueries.csv") else None
    qc = s["query"].str.lower().value_counts() if s is not None and len(s) else pd.Series(dtype=int)
    b.update(sj=sj, ap=ap, cf=cf, searches=s,
             targets=ins.target_companies(sj, ap, qc, con, b["talked"]),
             at_targets=ins.connections_at(con, sj, cf))

    b["job_prefs"] = ins.job_preferences()

    # presence: skills, what LinkedIn infers, what I follow
    b.update(skills=ins.skills_gap(), topics=ins.inferred_topics(), follows=ins.follows(),
             ads=ins.ads_clicked_monthly())

    # reports made by the pipeline (counts and headers only)
    for key, path in [("leak_report", C.PSEUDO / "leak_report.md"),
                      ("stats", C.DERIVED / "data_model_stats.md"),
                      ("model", C.DERIVED / "data_model.md")]:
        b[key] = path.read_text(encoding="utf-8") if path.exists() else ""
    return b
