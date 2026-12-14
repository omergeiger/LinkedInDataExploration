"""First exploration of the LinkedIn export.

Reads the pseudonymized files (data/derived/pseudo/), writes:
  data/derived/eda/report.md + *.png    aggregates; Claude may read
The private people file (real names) is written by src/pipeline/people.py, not here.
The numbers come from src/lib/insights.py (shared with the app); this script formats them.

Run: .venv/bin/python -I src/analysis/eda.py   (after src/pipeline/pseudonymize.py)
"""
from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd
from matplotlib.ticker import MaxNLocator

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))
import common as C  # noqa: E402
import insights as ins  # noqa: E402
import report as RP  # noqa: E402
from pseudo import has, missing  # noqa: E402
from report import BLUE, ORANGE, plt, table  # noqa: E402

TOP_COMPANIES = 25
TOP_COUNTERPARTS = 15
TOP_SKILLS = 15


def save(fig, name):
    return RP.save(fig, name, C.EDA)


def barh(series, title, name, color=BLUE):
    return RP.barh(series, title, name, C.EDA, color)


def bars(series, title, name, color=BLUE):
    return RP.bars(series, title, name, C.EDA, color)


def connections(R: list[str]) -> pd.DataFrame:
    con = ins.connections()
    if not has("Connections.csv"):
        R += ["## Connections", ""] + missing("Connections.csv")
        return con
    n = len(con)
    by_year = ins.connections_per_year(con)
    no_name = (con["Person"].isin(["", "[NAME]"])).sum()
    dated = con["dt"].dropna()
    R += ["## Connections", "",
          f"- Connections: **{n}**, from {dated.min():%Y-%m-%d} to {dated.max():%Y-%m-%d}." if len(dated) else
          f"- Connections: **{n}**; no connection dates in this export, so the per-year chart is skipped."]
    if "Has Email" in con:
        R.append(f"- With an email address: **{(con['Has Email'] == 'yes').sum()}** "
                 f"({(con['Has Email'] == 'yes').mean():.0%}).")
    for col, label in [("Company", "a company"), ("Position", "a title")]:
        R.append(f"- With {label}: {(con[col].str.strip() != '').mean():.0%}." if ins.filled(con, col)
                 else f"- No {col} values in this export (exports made after 2026-12-20 have none).")
    R.append(f"- Rows with no name or profile URL (likely closed accounts): {no_name}.")
    if ins.filled(con, "Company"):
        R.append(f"- Distinct companies: {con.loc[con['Company'].str.strip() != '', 'Company'].nunique()} "
                 f"(free text, not normalized).")
    if len(by_year):
        R += ["", bars(by_year, "New connections per year", "connections_per_year.png"), ""]
    if ins.filled(con, "Company"):
        R += [barh(ins.top_companies(con, TOP_COMPANIES), "Top 25 companies among connections",
                   "top_companies.png"), ""]
    if ins.filled(con, "Position"):
        sen = ins.seniority_counts(con)
        R += [barh(sen.head(12), "Connections by seniority (keyword buckets on title)", "seniority.png"), "",
              barh(ins.title_words(con), "Most common words in connection titles", "title_words.png"), ""]
        R += ["### Seniority buckets", ""] + table(sen, "Bucket")
    return con


def activity(R: list[str]) -> None:
    series = ins.activity_monthly()
    R += ["## My activity per month", ""]
    if not series:
        R += missing(*{n for _, n, _, _ in ins.ACTIVITY})
        return
    start = min(s.index.min() for s in series.values())
    end = max(s.index.max() for s in series.values())
    idx = pd.period_range(start, end, freq="M")
    fig, axes = plt.subplots(len(series), 1, figsize=(9, 1.5 * len(series) + 0.3), sharex=True, squeeze=False)
    axes = axes[:, 0]
    for ax, (label, s) in zip(axes, series.items()):
        s = s.reindex(idx, fill_value=0)
        ax.bar(range(len(idx)), s.values, color=BLUE, width=0.85)
        ax.set_title(label, fontsize=9)
        ax.grid(axis="x", visible=False)
        ax.yaxis.set_major_locator(MaxNLocator(integer=True))   # counts: no 0.5 ticks
    ticks = [i for i, p in enumerate(idx) if p.month == 1] or [0]
    axes[-1].set_xticks(ticks, [str(idx[i].year) for i in ticks])
    R += ["Each panel has its own scale. LinkedIn keeps some activity (searches especially) only for "
          "a limited time; the First column shows where each series starts.", "",
          save(fig, "activity_per_month.png"), ""]
    R += ["| Activity | Total | First | Last |", "|---|---|---|---|"]
    for label, s in series.items():
        R.append(f"| {label} | {int(s.sum())} | {s.index.min()} | {s.index.max()} |")
    R.append("")


def messages(R: list[str], conn_codes: set[str]) -> set[str]:
    """Message metadata; returns the codes of everyone I exchanged messages with."""
    R += ["## Messages (metadata only)", ""]
    if not has("messages.csv"):
        R += missing("messages.csv")
        return set()
    msgs = ins.message_rows()
    if msgs.empty:
        R += ["- No dated messages in this export.", ""]
        return set()
    sent = msgs["FROM"] == "ME"
    conv = msgs.groupby("CONVERSATION ID")
    counterpart, unknown = ins.counterparts(msgs)
    nameless = ins.nameless_messages(msgs)   # people pseudonymize could not tell apart: several at once
    cp = set(counterpart)
    per_year = msgs.groupby(msgs["dt"].dt.year).size()
    per_year.index = per_year.index.astype(int)
    hebrew = ins.hebrew_conversations(msgs)
    R += [f"- Messages: **{len(msgs)}** in **{conv.ngroups}** conversations, "
          f"{msgs['dt'].min():%Y-%m-%d} to {msgs['dt'].max():%Y-%m-%d}.",
          f"- Sent by me: {sent.sum()} ({sent.mean():.0%}); received: {(~sent).sum()}.",
          f"- Conversations with one message only: {(conv.size() == 1).sum()}; "
          f"median messages per conversation: {conv.size().median():.0f}.",
          f"- Distinct people I exchanged messages with (any conversation, groups too): {len(cp)}, "
          f"of which connections: "
          f"{len(cp & conn_codes)}.",
          f"- Conversations with a sender LinkedIn did not name (\"LinkedIn Member\", left out of the "
          f"counts above): {len(unknown)}."]
    if hebrew:
        R.append(f"- Conversations with any Hebrew text: {hebrew}.")
    R += ["", bars(per_year, "Messages per year", "messages_per_year.png"), ""]
    folders = msgs["FOLDER"].value_counts()
    if len(folders) > 1:
        R += ["### Folders", ""] + table(folders, "Folder")
    top_cp = pd.Series(dict(counterpart.most_common(TOP_COUNTERPARTS)))
    R += ["### Most frequent counterparts (codes)", "",
          "Messages per person, pseudonymized. `src/pipeline/reveal.py <code>` maps a code to a name.", ""]
    R += table(top_cp, "Code", "Messages")
    if nameless:
        R += [f"- Left out: {nameless} messages with someone the export doesn't identify (no profile URL, "
              "and a name that is missing or shared by several people). They show as [NAME] in the "
              "pseudonymized messages.", ""]
    return cp


def invitations(R: list[str]) -> None:
    R += ["## Invitations (pending and recent only)", ""]
    inv = ins.invitations()
    if inv.empty:
        R += missing("Invitations.csv") if not has("Invitations.csv") else ["- None in this export.", ""]
        return
    inv_m = ins.invitations_monthly(inv)
    fig, ax = plt.subplots(figsize=(8, 3))
    x = range(len(inv_m))
    cols = list(inv_m.columns)
    w = 0.8 / max(len(cols), 1)
    for k, (col, color) in enumerate(zip(cols, [BLUE, ORANGE] * len(cols))):
        ax.bar([i + (k - (len(cols) - 1) / 2) * w for i in x], inv_m[col].values, width=w - 0.04,
               color=color, label=col.title())
    ax.set_xticks(list(x), [str(p) for p in inv_m.index], rotation=45, ha="right")
    ax.legend(frameon=False)
    ax.grid(axis="x", visible=False)
    ax.set_title("Invitations per month, by direction")
    R += [f"- Invitations: {len(inv)}, {inv['dt'].min():%Y-%m-%d} to {inv['dt'].max():%Y-%m-%d}.",
          f"- With a personal message: {(inv['Message'].str.strip() != '').sum()}.", ""]
    R += table(inv["Direction"].value_counts(), "Direction")
    R += [save(fig, "invitations_per_month.png"), ""]


def endorsements(R: list[str]) -> tuple[set[str], set[str]]:
    R += ["## Endorsements", ""]
    er, eg = ins.endorsements()
    if er.empty and eg.empty:
        R += ["- None in this export.", ""]
        return set(), set()
    R += [f"- Received: {len(er)} from {er['Endorser'].nunique()} people; given: {len(eg)} to "
          f"{eg['Endorsee'].nunique()} people.", ""]
    if len(er):
        R += [barh(er["Skill Name"].value_counts().head(TOP_SKILLS), "Top skills I was endorsed for",
                   "skills_received.png"), ""]
    if len(eg):
        R += [barh(eg["Skill Name"].value_counts().head(TOP_SKILLS), "Top skills I endorsed others for",
                   "skills_given.png", color=ORANGE), ""]
    return set(er["Endorser"]), set(eg["Endorsee"])


def interactions(R: list[str], n: int, conn_codes: set[str], cp: set[str],
                 endorsed_me: set[str], i_endorsed: set[str]) -> None:
    if not n:
        return
    sets = ins.interaction_sets(conn_codes, cp, endorsed_me, i_endorsed)
    any_ = set().union(*sets.values())
    R += ["## How many connections I interacted with", "",
          "| Interaction | Connections | Share of connections |", "|---|---|---|"]
    for k, s in sets.items():
        R.append(f"| {k} | {len(s)} | {len(s) / n:.0%} |")
    R += [f"| Any of these | {len(any_)} | {len(any_) / n:.0%} |", ""]


def jobs(R: list[str], con: pd.DataFrame) -> pd.DataFrame:
    """Saved jobs and followed companies; returns connections at those companies."""
    R += ["## Jobs and companies", ""]
    sj = ins.saved_jobs()
    cf = ins.company_follows()
    R += [f"- Saved jobs: {len(sj)} at {sj['Company Name'].nunique()} companies. "
          f"Companies followed: {len(cf)}.", ""]
    if len(sj):
        R += [barh(sj["Company Name"].value_counts().head(15), "Companies with the most saved jobs",
                   "saved_jobs_companies.png"), ""]
    if not ins.filled(con, "Company"):
        R += ["- Skipped: connections at companies I saved a job at or follow (this export has no "
              "company for connections, e.g. one made after the 2026-12-20 cutoff).", ""]
        return con.iloc[0:0]
    hit = ins.connections_at(con, sj, cf)
    R += [f"- Connections working at a company I saved a job at or follow (exact name match): "
          f"**{len(hit)}**, across {hit['Company'].nunique()} companies. Names are in the private people file "
          f"(`src/pipeline/people.py`).", ""]
    return hit


def main():
    if not C.PSEUDO.is_dir():
        raise SystemExit("No pseudonymized copies yet: run src/pipeline/pseudonymize.py first.")
    R = ["# LinkedIn export: first exploration", "",
         "Generated by `src/analysis/eda.py` from the pseudonymized export (people appear as codes like P0042; "
         "me = ME). Aggregates only. Local only: never commit or publish.", ""]
    con = connections(R)
    conn_codes = ins.conn_codes(con)
    activity(R)
    cp = messages(R, conn_codes)
    invitations(R)
    endorsed_me, i_endorsed = endorsements(R)
    interactions(R, len(con), conn_codes, cp, endorsed_me, i_endorsed)
    jobs(R, con)
    C.EDA.mkdir(parents=True, exist_ok=True)
    (C.EDA / "report.md").write_text("\n".join(R) + "\n", encoding="utf-8")
    print(f"wrote {C.EDA / 'report.md'} and charts")


if __name__ == "__main__":
    main()
