"""Job search: what I searched for, which jobs I saved and applied to, and who I know there.

Reads data/derived/pseudo/ only. Writes data/derived/analysis/job_search.md (codes only).
Companies are matched by exact name, lowercased (company names are free text).

Run: .venv/bin/python -I src/analysis/job_search.py   (after src/pipeline/pseudonymize.py)
"""
from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))
import common as C  # noqa: E402
import insights as ins  # noqa: E402
import messages as M  # noqa: E402
from pseudo import has, missing  # noqa: E402
from report import frame, table  # noqa: E402

TOP_QUERIES = 30           # (thresholds: src/lib/insights.py)
TOP_COMPANIES = 30
TOP_UNTOUCHED = 10


def searches(R: list[str]) -> pd.Series:
    """Search report section; returns query counts (lowercased) for the company table."""
    R += ["## Searches", ""]
    if not has("SearchQueries.csv"):
        R += missing("SearchQueries.csv")
        return pd.Series(dtype=int)
    s = ins.searches()
    if s.empty:
        R += ["- No search queries in this export.", ""]
        return pd.Series(dtype=int)
    q = s["query"]
    counts = q.str.lower().value_counts()
    dated = s["dt"].dropna()
    span = (f" from {dated.min():%Y-%m-%d} to {dated.max():%Y-%m-%d}" if len(dated) else "")
    R += [f"- Searches: {len(q)}{span} (LinkedIn keeps only recent searches); "
          f"distinct queries: {q.str.lower().nunique()}.",
          f"- Searches for a person (the query became a code, or {ins.HIDDEN_NAME} where a name was removed): "
          f"{s['person'].mean():.0%}.", "", "### Searches per month", ""]
    if len(dated):
        R += table(dated.dt.to_period("M").value_counts().sort_index(), "Month", "Searches")
    else:
        R += ["- Skipped: no search dates in this export.", ""]
    R += ["### Top queries", ""] + table(counts.head(TOP_QUERIES), "Query", "Times")
    return counts


def saved_and_applied(R: list[str]) -> tuple[pd.DataFrame, pd.DataFrame]:
    R += ["## Saved jobs and applications", ""]
    sj = ins.saved_jobs()
    ap = ins.applications()
    if sj.empty and ap.empty:
        R += ["- No saved jobs or applications in this export.", ""]
        return sj, ap
    years = ins.saved_and_applied_per_year(sj, ap)
    R += [f"- Saved jobs: {len(sj)} at {sj['Company Name'].nunique()} companies; applications through "
          f"LinkedIn: {len(ap)}. Applications made outside LinkedIn are not in the export.", ""]
    R += frame(years.reset_index(names="Year"))
    if len(ap):
        R += ["### Applications through LinkedIn", ""]
        R += frame(pd.DataFrame({"Date": ap["dt"].dt.strftime("%Y-%m-%d"), "Company": ap["Company Name"],
                                 "Title": ap["Job Title"]}).sort_values("Date", ascending=False))
    if len(sj):
        words = ins.word_counts(sj["Job Title"], r"[^\W\d_]+", ins.TITLE_STOP)
        R += ["### Words in saved job titles", ""] + table(words, "Word", "Times")
    return sj, ap


def targets(R: list[str], sj: pd.DataFrame, ap: pd.DataFrame, query_counts: pd.Series) -> None:
    R += ["## Target companies and who I know there", ""]
    con = ins.connections()
    talked = (ins.talked_with(M.conversations(M.load_messages()))
              if has("messages.csv") and not (sj.empty and ap.empty) else set())
    tg = ins.target_companies(sj, ap, query_counts, con, talked)
    if tg["no_jobs"]:
        R += ["- No saved jobs or applications to take target companies from.", ""]
        return
    if tg["no_company"]:
        R += ["- This export has no company for connections (exports made after 2026-12-20 have none), "
              "so connections can't be matched to companies and coverage is unknown.", ""]
        return
    t, since, latest = tg["table"], tg["since"], tg["latest"]
    if since is None:
        R += ["- Skipped: no saved job or application has a date in this export, so there is no "
              "current search to take target companies from.", ""]
    if len(t):
        R += [f"Companies with a saved job or an application through LinkedIn from {since:%Y-%m-%d} to "
              f"{latest:%Y-%m-%d} ({ins.TARGET_WINDOW_DAYS} days up to the latest one). `Searched` counts "
              f"searches whose text contains the company name; `Messaged` counts connections there I've "
              f"had any conversation with.", "",
              f"- Target companies: {len(t)}; with no connection at all: {(t['Connections'] == 0).mean():.0%}; "
              f"with someone I've messaged: {(t['Messaged'] > 0).mean():.0%}.", ""]
        R += frame(t.head(TOP_COMPANIES))
    elif since is not None:
        R += [f"- No saved job or application from {since:%Y-%m-%d} to {latest:%Y-%m-%d} names a company.", ""]
    untouched = tg["untouched"].head(TOP_UNTOUCHED)
    R += ["### Companies where I know many people but didn't save a job, apply or search", "",
          "Over the whole export, not only the window above.", ""]
    R += table(untouched, "Company", "Connections") if len(untouched) else ["- None.", ""]


def main():
    out = C.ANALYSIS / "job_search.md"
    R = ["# Job search", "",
         "Generated by `src/analysis/job_search.py` from the pseudonymized export. People are codes "
         "(`src/pipeline/reveal.py <code>` for a name). Local only: never commit or publish.", ""]
    qc = searches(R)
    sj, ap = saved_and_applied(R)
    targets(R, sj, ap, qc)
    C.ANALYSIS.mkdir(parents=True, exist_ok=True)
    out.write_text("\n".join(R) + "\n", encoding="utf-8")
    print(f"wrote {out}")


if __name__ == "__main__":
    main()
