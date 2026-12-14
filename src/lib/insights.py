"""Insights over the pseudonymized copies, shared by the markdown reports (src/analysis/)
and the Streamlit app (src/app/), so the two can't drift apart.

Pure functions: they read data/derived/pseudo/ through pseudo.load and return frames,
series and numbers. Nothing here writes files, draws charts or prints. People are codes
(P0042; the owner = ME). Any file or column may be missing: every function returns an
empty result for that, never an error.
"""
from __future__ import annotations

import re
from collections import Counter

import pandas as pd

import common as C
import messages as M
from pseudo import has, load, load_glob

# ------------------------------------------------------------------ thresholds
RECENT_DAYS = 180          # inbox: window for "waiting on me" and "unanswered"
STRONG_TIE_MIN_MSGS = 15   # ties: messages with one person to count as a strong tie
DORMANT_YEARS = 2          # ties: a strong tie is dormant after this long without a message
ACTIVE_DAYS = 365          # ties: a tie is active if we wrote within this window
TARGET_WINDOW_DAYS = 365   # jobs: saved jobs within this long of the latest one count as the current search
WARM_CODES_SHOWN = 5       # jobs: codes listed per company for people I've messaged there

SENIORITY = [  # first match wins
    ("Founder / owner", r"\bfounder|co-?founder|\bowner\b"),
    ("C-level", r"\b(ceo|cto|cfo|coo|cpo|cmo|ciso)\b|\bchief\b"),
    ("VP", r"\bvp\b|vice president"),
    ("Director / head", r"director|\bhead\b"),
    ("Manager / lead", r"manager|\blead\b|\bleader\b"),
    ("Senior IC (principal, staff, architect)", r"principal|\bstaff\b|architect|fellow"),
    ("Recruiting / HR", r"recruit|talent|\bhr\b|human resources|people partner"),
    ("Student / intern", r"student|intern\b|internship"),
    ("Individual contributor", r"engineer|developer|scientist|analyst|designer|researcher|"
                               r"consultant|specialist|programmer|data|algorithm|software"),
    ("Professor / academic", r"professor|lecturer|postdoc|ph\.?d"),
]
STOP = set("""a an and the of at for in to with & - | / , @ i ii iii sr jr senior junior
 at the co ltd inc group team r&d rnd""".split())
TITLE_STOP = set("""a an and the of at for in to with & - | / , @ i ii iii r d sr jr""".split())
CODE_ONLY = re.compile(r"(P\d{4}\s*)+")
HIDDEN_NAME = "[NAME]"     # pseudonymize's mark for a name it removed without a code
# LinkedIn placeholder employers, not real companies
NOT_A_COMPANY = r"^(stealth\b.*|.*\bfreelanc.*|self[- ]?employed|independent.*|confidential)$"

ACTIVITY = [  # label, file, date column, filter
    ("Posts (Shares)", "Shares.csv", "Date", None),
    ("Comments", "Comments.csv", "Date", None),
    ("Reactions", "Reactions.csv", "Date", None),
    ("Messages sent", "messages.csv", "DATE", lambda d: d["FROM"] == "ME"),
    ("Messages received", "messages.csv", "DATE", lambda d: d["FROM"] != "ME"),
    ("Searches", "SearchQueries.csv", "Time", None),
]


# ------------------------------------------------------------------ helpers
def filled(df: pd.DataFrame, col: str) -> bool:
    """The column exists and has any value (exports after 2026-12-20 drop company and title)."""
    return col in df and (df[col].fillna("").astype(str).str.strip() != "").any()


def seniority(title: str) -> str:
    t = title.lower()
    if not t.strip():
        return "No title"
    for label, rx in SENIORITY:
        if re.search(rx, t):
            return label
    return "Other"


def word_counts(texts: pd.Series, pattern: str, stop: set[str], n: int = 25) -> pd.Series:
    """The n most common words (lowercased) matching pattern, stop words left out."""
    words = Counter(w for t in texts.str.lower() for w in re.findall(pattern, t)
                    if w not in stop and len(w) > 1)
    return pd.Series(dict(words.most_common(n)), dtype=int)


def per_year(dt: pd.Series) -> pd.Series:
    """Counts per calendar year, int index, sorted."""
    s = dt.dropna().dt.year.value_counts().sort_index().astype(int)
    s.index = s.index.astype(int)
    return s


# ------------------------------------------------------------------ connections
def connections() -> pd.DataFrame:
    """Connections with a parsed 'dt'. Person, Company and Position always exist (maybe empty)."""
    con = load("Connections.csv", ["Connected On", "Person", "Company", "Position"])
    con["dt"] = C.to_dt(con["Connected On"])
    return con


def conn_codes(con: pd.DataFrame) -> set[str]:
    return set(con["Person"]) - M.NOT_A_PERSON


def connections_per_year(con: pd.DataFrame) -> pd.Series:
    by_year = con.groupby(con["dt"].dt.year).size().astype(int)
    by_year.index = by_year.index.astype(int)
    return by_year


def top_companies(con: pd.DataFrame, n: int = 25) -> pd.Series:
    if not filled(con, "Company"):
        return pd.Series(dtype=int)
    return con.loc[con["Company"].str.strip() != "", "Company"].value_counts().head(n)


def seniority_counts(con: pd.DataFrame) -> pd.Series:
    if not filled(con, "Position"):
        return pd.Series(dtype=int)
    return con["Position"].map(seniority).value_counts()


def title_words(con: pd.DataFrame, n: int = 25) -> pd.Series:
    if not filled(con, "Position"):
        return pd.Series(dtype=int)
    return word_counts(con["Position"], r"[a-z][a-z&+.]+", STOP, n)


# ------------------------------------------------------------------ activity
def activity_monthly() -> dict[str, pd.Series]:
    """Per activity (posts, comments, ...): counts per month (Period index). Absent files left out."""
    series = {}
    for label, name, col, filt in ACTIVITY:
        if not has(name):
            continue
        df = load(name, [col, "FROM"])
        if filt is not None:
            df = df[filt(df)]
        d = C.to_dt(df[col]).dropna()
        s = d.dt.tz_convert(None).dt.to_period("M").value_counts().sort_index()
        if len(s):
            series[label] = s
    return series


def yearly(name: str, col: str, filt=None) -> pd.Series:
    df = load(name, [col, "FROM"])
    if filt is not None:
        df = df[filt(df)]
    d = C.to_dt(df[col]).dropna()
    return d.dt.year.value_counts().sort_index()


def yearly_activity(con: pd.DataFrame) -> pd.DataFrame:
    """Network and activity per year: one column per series present, Year as index."""
    cols = {
        "New connections": con["dt"].dt.year.value_counts().sort_index() if len(con) else pd.Series(dtype=int),
        "Messages sent": yearly("messages.csv", "DATE", lambda d: d["FROM"] == "ME"),
        "Messages received": yearly("messages.csv", "DATE", lambda d: d["FROM"] != "ME"),
        "Posts": yearly("Shares.csv", "Date"),
        "Comments": yearly("Comments.csv", "Date"),
        "Reactions": yearly("Reactions.csv", "Date"),
    }
    cols = {k: v for k, v in cols.items() if len(v)}
    if not cols:
        return pd.DataFrame()
    yr = pd.DataFrame(cols).fillna(0).astype(int).sort_index()
    yr.index = yr.index.astype(int)
    return yr


# ------------------------------------------------------------------ messages
def message_rows() -> pd.DataFrame:
    """Dated messages in file order, with a UTC 'dt'; empty if the export has none."""
    msgs = load("messages.csv", ["CONVERSATION ID", "FROM", "TO", "DATE", "CONTENT", "FOLDER"])
    msgs["dt"] = C.to_dt(msgs["DATE"])
    return msgs[msgs["dt"].notna()]


def counterparts(msgs: pd.DataFrame) -> tuple[Counter, set[str]]:
    """Messages per person I exchanged messages with, and the unnamed senders left out of it.
    Placeholders that stand for no one in particular ([NAME]) are not people and not counted."""
    counterpart = Counter()
    for f, t in zip(msgs["FROM"], msgs["TO"]):
        for c in {f, *t.split(";")} - M.NOT_A_PERSON:
            counterpart[c] += 1
    unknown = {c for c in counterpart if M.is_unknown(c)}   # senders LinkedIn did not name
    for c in unknown:
        del counterpart[c]
    return counterpart, unknown


def nameless_messages(msgs: pd.DataFrame) -> int:
    """Messages with someone the export doesn't identify (no profile URL, a name missing or shared
    by several people): pseudonymize writes them as [NAME]. Left out of counterparts."""
    return sum(HIDDEN_NAME in {f, *t.split(";")} for f, t in zip(msgs["FROM"], msgs["TO"]))


def hebrew_conversations(msgs: pd.DataFrame) -> int:
    return int(msgs.groupby("CONVERSATION ID")["CONTENT"].apply(
        lambda s: s.str.contains("[֐-׿]", regex=True).any()).sum())


def talked_with(cv: pd.DataFrame) -> set[str]:
    """Everyone in any conversation with me, groups included."""
    return set().union(*cv["people"]) if len(cv) else set()


# ------------------------------------------------------------------ invitations, endorsements
def invitations() -> pd.DataFrame:
    inv = load("Invitations.csv", ["Sent At", "Direction", "Message"])
    inv["dt"] = C.to_dt(inv["Sent At"])
    return inv[inv["dt"].notna()]


def invitations_monthly(inv: pd.DataFrame) -> pd.DataFrame:
    return inv.groupby([inv["dt"].dt.tz_convert(None).dt.to_period("M"), "Direction"]).size().unstack(fill_value=0)


def endorsements() -> tuple[pd.DataFrame, pd.DataFrame]:
    """(received, given)."""
    return (load("Endorsement_Received_Info.csv", ["Endorser", "Skill Name"]),
            load("Endorsement_Given_Info.csv", ["Endorsee", "Skill Name"]))


def interaction_sets(conn: set[str], cp: set[str], endorsed_me: set[str],
                     i_endorsed: set[str]) -> dict[str, set[str]]:
    """Connections I interacted with, per kind of interaction."""
    return {"Messaged": cp & conn, "Endorsed me": endorsed_me & conn, "I endorsed": i_endorsed & conn}


# ------------------------------------------------------------------ jobs
def saved_jobs() -> pd.DataFrame:
    sj = load_glob("Jobs/Saved Jobs*.csv", ["Saved Date", "Job Title", "Company Name"])
    sj["dt"] = C.to_dt(sj["Saved Date"]).dt.tz_convert(None)
    return sj


def applications() -> pd.DataFrame:
    ap = load_glob("Jobs/Job Applications*.csv", ["Application Date", "Company Name", "Job Title"])
    ap["dt"] = C.to_dt(ap["Application Date"]).dt.tz_convert(None)
    return ap


def company_follows() -> pd.DataFrame:
    return load("Company Follows.csv", ["Organization"])


def connections_at(con: pd.DataFrame, sj: pd.DataFrame, cf: pd.DataFrame) -> pd.DataFrame:
    """Connections working at a company I saved a job at or follow (exact name, lowercased)."""
    if not filled(con, "Company"):
        return con.iloc[0:0]
    cos = set(sj["Company Name"].str.strip().str.lower()) | set(cf["Organization"].str.strip().str.lower())
    return con[con["Company"].str.strip().str.lower().isin(cos - {""})]


def searches() -> pd.DataFrame:
    """Non-empty search queries with a naive 'dt' and 'person' (a search for a person: the query
    became a code, or holds [NAME] where a name was removed)."""
    s = load("SearchQueries.csv", ["Time", "Search Query"])
    s["dt"] = C.to_dt(s["Time"]).dt.tz_convert(None)
    s["query"] = s["Search Query"].str.strip()
    s = s[s["query"] != ""].copy()
    s["person"] = s["query"].str.fullmatch(CODE_ONLY.pattern) | s["query"].str.contains(HIDDEN_NAME, regex=False)
    return s


def saved_and_applied_per_year(sj: pd.DataFrame, ap: pd.DataFrame) -> pd.DataFrame:
    years = pd.DataFrame({"Saved": sj["dt"].dt.year.value_counts(),
                          "Applied on LinkedIn": ap["dt"].dt.year.value_counts()}).fillna(0).astype(int).sort_index()
    years.index = years.index.astype(int)
    return years


def target_companies(sj: pd.DataFrame, ap: pd.DataFrame, query_counts: pd.Series, con: pd.DataFrame,
                     talked: set[str], window_days: int = TARGET_WINDOW_DAYS) -> dict:
    """Companies of the current search (saved jobs and applications within window_days of the
    latest one), with how many connections I have there and how many of them I've messaged.

    Keys: 'no_jobs' (no saved job or application), 'no_company' (no company for connections),
    'since'/'latest' (None when nothing is dated), 'table', and 'untouched': companies where I
    know many people but saved no job, applied or searched, over the whole export."""
    out = {"table": pd.DataFrame(), "since": None, "latest": None, "untouched": pd.Series(dtype=int),
           "no_jobs": sj.empty and ap.empty, "no_company": not filled(con, "Company")}
    if out["no_jobs"] or out["no_company"]:
        return out
    latest = pd.concat([sj["dt"], ap["dt"]]).max()
    since = None if pd.isna(latest) else latest - pd.Timedelta(days=window_days)

    def per_company(df: pd.DataFrame) -> pd.Series:
        cur = df[df["dt"] >= since] if since is not None else df.iloc[0:0]
        n = cur.groupby(cur["Company Name"].fillna("").str.strip()).size()
        return n[n.index != ""]

    def searched(key: str) -> int:
        rx = re.compile(rf"(?<!\w){re.escape(key)}(?!\w)")
        return int(sum(c for qq, c in query_counts.items() if rx.search(qq)))

    saved, applied = per_company(sj), per_company(ap)
    order = saved.add(applied, fill_value=0).sort_values(ascending=False, kind="stable")
    co = con["Company"].str.strip().str.lower()
    rows = []
    for name in order.index:
        key = name.lower()
        there = con[co == key]
        warm = [p for p in there["Person"] if p in talked]
        rows.append({"Company": name, "Saved jobs": int(saved.get(name, 0)), "Applied": int(applied.get(name, 0)),
                     "Searched": searched(key), "Connections": len(there), "Messaged": len(warm),
                     "Codes (messaged)": " ".join(warm[:WARM_CODES_SHOWN])})
    # untouched: compare on the stripped, lowercased name; show the stripped label
    touched = {str(c).strip().lower() for c in pd.concat([sj["Company Name"], ap["Company Name"]]).dropna()}
    named = con.assign(co=co)[(co != "") & ~co.str.match(NOT_A_COMPANY)]
    big = named.groupby("co").agg(Company=("Company", lambda s: s.str.strip().mode().iloc[0]),
                                  n=("Person", "size")).sort_values("n", ascending=False, kind="stable")
    # .loc keeps the columns when there are no rows (a plain [] on an empty list selects columns)
    big = big.loc[[k not in touched and not searched(k) for k in big.index]]
    out.update(table=pd.DataFrame(rows), since=since, latest=latest,
               untouched=pd.Series(big["n"].values, index=big["Company"].values, dtype=int))
    return out


# ------------------------------------------------------------------ inbox
def one_to_one(cv: pd.DataFrame, conn: set[str]) -> pd.DataFrame:
    """One-to-one conversations, with 'connection' (yes/no) and 'bulk' (mass mail)."""
    one = cv[~cv["group"] & (cv["other"] != "")].copy()
    one["connection"] = one["other"].isin(conn).map({True: "yes", False: "no"})
    one["bulk"] = one.apply(M.is_bulk, axis=1, conn=conn) if len(one) else pd.Series(dtype=bool)
    return one


def waiting_on_me(one: pd.DataFrame, since: pd.Timestamp) -> pd.DataFrame:
    """Conversations I took part in where the other person wrote last, newest first.
    Emoji-only endings and mass mail left out. 'asks': a question in their last message."""
    wait = one[(one["last"] >= since) & (one["last_sender"] != "ME") & (one["me_sent"] > 0)
               & ~one["bulk"] & one["last_text"].map(M.has_words)].sort_values("last", ascending=False)
    return wait.assign(asks=wait["last_text"].str.contains(r"\?", regex=True).map({True: "yes", False: ""}))


def unanswered(one: pd.DataFrame, since: pd.Timestamp) -> tuple[pd.DataFrame, pd.DataFrame]:
    """(personal, mass mail): people who wrote first and got no reply from me."""
    un = one[(one["last"] >= since) & ~one["i_started"] & (one["me_sent"] == 0)]
    return un[~un["bulk"]].sort_values("last", ascending=False), un[un["bulk"]]


def reply_rates(one: pd.DataFrame) -> pd.DataFrame:
    """Per year a conversation started (mass mail left out): conversations, how many I started,
    and the share answered when I started (they_replied) and when they did (i_replied)."""
    real = one[~one["bulk"]].copy()
    real["year"] = real["first"].dt.year
    by = real.groupby("year").agg(conversations=("cid", "size"), i_started=("i_started", "sum"))
    mine = real[real["i_started"]].groupby("year")["answered"].agg(["size", "mean"])
    theirs = real[~real["i_started"]].groupby("year")["answered"].agg(["size", "mean"])
    by["they_replied"] = mine["mean"].reindex(by.index)
    by["i_replied"] = theirs["mean"].reindex(by.index)
    return by


def reply_hours(m: pd.DataFrame, one: pd.DataFrame) -> pd.DataFrame:
    """Reply gaps (replier ME/THEM, hours) in one-to-one conversations without mass mail."""
    return M.reply_gaps(m[m["CONVERSATION ID"].isin(one.loc[~one["bulk"], "cid"])])


# ------------------------------------------------------------------ ties
def tie_table(cv: pd.DataFrame, end: pd.Timestamp, conn: set[str],
              active_days: int = ACTIVE_DAYS) -> pd.DataFrame:
    """Per person (one-to-one, mass mail left out): messages, conversations, first, last,
    years_silent, active, connection."""
    t = M.ties(cv, conn)
    t["years_silent"] = ((end - t["last"]).dt.days / 365.25).round(1)
    t["active"] = (end - t["last"]).dt.days <= active_days
    t["connection"] = t.index.isin(conn)
    return t


def strong_ties(t: pd.DataFrame, min_msgs: int = STRONG_TIE_MIN_MSGS) -> pd.DataFrame:
    return t[t["messages"] >= min_msgs].sort_values("messages", ascending=False)


def dormant_ties(strong: pd.DataFrame, years: float = DORMANT_YEARS) -> pd.DataFrame:
    """Strong ties with no message for over `years`: candidates to get back in touch with."""
    return strong[strong["years_silent"] > years]


def active_ties(t: pd.DataFrame) -> pd.DataFrame:
    return t[t["active"]].sort_values("messages", ascending=False)


def cohort_messaged(con: pd.DataFrame, conn: set[str], talked: set[str]) -> pd.DataFrame:
    """Per year connected: connections, and the share I ever messaged (any conversation)."""
    coh = con[con["dt"].notna() & con["Person"].isin(conn)]
    if coh.empty:
        return pd.DataFrame(columns=["Connected in", "Connections", "Ever messaged"])
    g = coh.groupby(coh["dt"].dt.year)["Person"]
    return pd.DataFrame({"Connected in": g.size().index.astype(int), "Connections": g.size().values,
                         "Ever messaged": g.apply(lambda s: s.isin(talked).mean()).values})


# ------------------------------------------------------------------ network
def with_seniority(con: pd.DataFrame) -> pd.DataFrame:
    """Connections with 'Seniority' (keyword buckets on the title; 'No title' when none)."""
    return con.assign(Seniority=con["Position"].map(seniority))


def company_concentration(con: pd.DataFrame, top: int = 10) -> float | None:
    """Share of connections (with a company) at the top `top` companies; None without companies."""
    cos = con.loc[con["Company"].str.strip() != "", "Company"]
    return float(cos.value_counts().head(top).sum() / len(cos)) if len(cos) else None


# ------------------------------------------------------------------ presence
def skills_gap() -> pd.DataFrame:
    """Skills I list (Skills.csv) and skills others endorsed me for, side by side:
    Skill, Listed (bool), Endorsements. Most endorsed first."""
    listed = load("Skills.csv", ["Name"])["Name"].str.strip()
    er = load("Endorsement_Received_Info.csv", ["Skill Name"])["Skill Name"].str.strip()
    counts = er[er != ""].value_counts()
    skills = sorted(set(listed[listed != ""]) | set(counts.index), key=str.lower)
    df = pd.DataFrame({"Skill": skills})
    df["Listed"] = df["Skill"].isin(set(listed))
    df["Endorsements"] = df["Skill"].map(counts).fillna(0).astype(int)
    return df.sort_values(["Endorsements", "Skill"], ascending=[False, True]).reset_index(drop=True)


def inferred_topics() -> pd.DataFrame:
    """LinkedIn's inferred topics about me (Topical_profile_inferences*.csv), highest score first."""
    t = load_glob("Topical_profile_inferences*.csv", ["ScoreType", "Topic", "Value", "Type"])
    t = t[t["Topic"].str.strip() != ""].copy()
    t["Value"] = pd.to_numeric(t["Value"], errors="coerce")
    return t.sort_values("Value", ascending=False).reset_index(drop=True)


def follows() -> dict[str, pd.DataFrame]:
    """What I follow: hashtags, companies, members (each may be empty)."""
    return {"Hashtags": load("Hashtag_Follows.csv", ["HashTag", "CreatedTime", "State"]),
            "Companies": load("Company Follows.csv", ["Organization", "Followed On"]),
            "Members": load("Member_Follows.csv", ["Date", "Status", "Person"])}


def ads_clicked_monthly() -> pd.Series:
    d = C.to_dt(load("Ads Clicked.csv", ["Ad clicked Date"])["Ad clicked Date"]).dropna()
    return d.dt.tz_convert(None).dt.to_period("M").value_counts().sort_index()


def active_months(series: pd.Series, end: pd.Timestamp, months: int = 12) -> int:
    """Of the last `months` months up to end, how many have any activity in a monthly series."""
    last = pd.Period(end, freq="M")
    window = pd.period_range(last - (months - 1), last, freq="M")
    return int(series.reindex(window, fill_value=0).gt(0).sum())


def job_preferences() -> dict[str, str]:
    """My job seeker preferences (Jobs/Job Seeker Preferences.csv), non-empty fields only."""
    p = load_glob("Jobs/Job Seeker Preferences*.csv")
    if p.empty:
        return {}
    row = p.iloc[0]
    return {k: str(v) for k, v in row.items() if str(v).strip()}


# ------------------------------------------------------------------ reports made by the pipeline
def md_tables(text: str) -> list[tuple[str, pd.DataFrame]]:
    """Every markdown table in a report, with the heading above it: (heading, frame of strings).
    A bold line (**`File.csv`**) counts as a heading too, as the stats report labels its tables so."""
    out, heading, rows = [], "", []

    def flush():
        if len(rows) >= 2:
            cols = rows[0]
            body = [r + [""] * (len(cols) - len(r)) for r in rows[2:]]
            out.append((heading, pd.DataFrame([r[:len(cols)] for r in body], columns=cols)))
        rows.clear()

    for line in text.splitlines():
        if line.startswith("|"):
            rows.append([c.strip() for c in line.strip().strip("|").split("|")])
            continue
        flush()
        if line.startswith("#"):
            heading = line.lstrip("#").strip()
        elif line.startswith("**") and line.rstrip().endswith("**"):
            heading = line.strip().strip("*").strip("`")
    flush()
    return out
