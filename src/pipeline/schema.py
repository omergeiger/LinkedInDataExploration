"""Data model of the LinkedIn export.

Writes:
  data/derived/data_model.md         this export's schema (files, columns, kinds, join keys, Mermaid),
                                     ending with what it has beyond reference/linkedin_data_model.md
  data/derived/data_model_stats.md   rows, fill rates, date ranges, join coverage. Local only.

The committed reference/linkedin_data_model.md is LinkedIn's format for any account (names and
join keys, no kinds) and is never written here: the owner adds new files or columns by hand.

Account files are read by header only: their rows are never loaded.

Run: .venv/bin/python -I src/pipeline/schema.py
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))
import common as C  # noqa: E402


ID_RE = re.compile(r"[0-9a-f]{8}-[0-9a-f-]{27}")   # LinkedIn puts an ID in one header


def label(col: str) -> str:
    return ID_RE.sub("<id>", col)


def known_columns() -> tuple[dict[str, set[str]], set[str]]:
    """LinkedIn's own headers, from reference/linkedin_data_model.md: per file, and all of them."""
    per_file: dict[str, set[str]] = {}
    cur = None
    p = C.SCHEMA
    for line in (p.read_text(encoding="utf-8").splitlines() if p.exists() else []):
        m = re.fullmatch(r"\*\*`(.+)`\*\*", line.strip())
        if m:
            cur = per_file.setdefault(m.group(1), set())
        elif cur is not None and line.startswith("| ") and not line.startswith(("| Column", "| (")):
            cur.add(line.split("|")[1].strip())
    return per_file, set().union(*per_file.values()) if per_file else set()


def pseudo_headers(f: str) -> set[str]:
    p = C.PSEUDO / f
    return set(pd.read_csv(p, nrows=0, dtype=str).columns) if p.exists() else set()


def allowed_columns(f: str, cols, account: bool, known) -> list[str]:
    """Headers shown in the data model and stats: a header must be one of
    LinkedIn's known headers or, for a file that is copied, appear unchanged in its scrubbed
    pseudo copy. Anything else (a name, an email, a data row read as a header) is not shown."""
    per_file, every = known
    ok = per_file.get(f, set()) | every | (set() if account else pseudo_headers(f))
    return [c for c in cols if label(c) in ok]

GROUPS = [
    ("Network", ["Connections.csv", "Invitations.csv", "Notes.csv", "Member_Follows.csv",
                 "Company Follows.csv", "Hashtag_Follows.csv"]),
    ("Endorsements and recommendations", ["Endorsement_Given_Info.csv", "Endorsement_Received_Info.csv",
                                          "Recommendations_Given.csv", "Recommendations_Received.csv",
                                          "Reviews.csv", "Skills.csv"]),
    ("Messages", ["messages.csv", "guide_messages.csv", "learning_coach_messages.csv",
                  "learning_role_play_messages.csv", "LearningCoachMessages.csv"]),
    ("My activity", ["Shares.csv", "Comments.csv", "Reactions.csv", "InstantReposts.csv",
                     "Rich_Media.csv", "Saved_Items.csv", "SearchQueries.csv", "Events.csv"]),
    ("Profile and career", ["Profile.csv", "Profile Summary.csv", "Positions.csv", "Education.csv",
                            "Languages.csv", "Learning.csv"]),
    ("Jobs", ["Jobs/Job Applications.csv", "Jobs/Job Seeker Preferences.csv", "Jobs/Saved Jobs.csv",
              "Jobs/Saved Jobs_1.csv", "SavedJobAlerts.csv",
              "Job Applicant Saved Screening Question Responses.csv"]),
    ("Ads", ["Ads Clicked.csv", "LAN Ads Engagement.csv", "Topical_profile_inferences_alpha.csv"]),
]

JOIN_HINTS = [  # (regex on column name, join key)
    (r"profile ?url|public url|^url$|inviterprofileurl|inviteeprofileurl|recipient profile urls", "profile URL"),
    (r"first name|last name|^fullname$|^from$|^to$|reviewee|reviewer", "person name"),
    (r"^company$|company name|^organization$", "company name"),
    (r"conversation id", "conversation ID"),
    (r"^position$|job title|^title$", "job title"),
    (r"skill name|^name$", "skill name"),
]


def kind(col: str, s: pd.Series) -> str:
    v = s[s.str.strip() != ""]
    if v.empty:
        return "empty"
    sample = v.head(300)
    if C.to_dt(sample).notna().mean() > 0.8 and not sample.str.fullmatch(r"\d+").all():
        return "date"
    if sample.str.contains(r"https?://", regex=True).mean() > 0.5:
        return "url"
    if sample.str.fullmatch(r"-?\d+(\.\d+)?").mean() > 0.9:
        return "number"
    if sample.str.len().mean() > 60:
        return "free text"
    if v.nunique() <= max(12, len(v) * 0.05):
        return "category"
    return "text"


def join_key(col: str) -> str:
    c = col.strip().lower()
    for rx, key in JOIN_HINTS:
        if re.search(rx, c):
            return key
    return ""


MERMAID = """```mermaid
erDiagram
  ME ||--o{ CONNECTION : "Connections.csv"
  CONNECTION }o--o| COMPANY : "Company (free text)"
  ME ||--o{ POSITION : "Positions.csv"
  POSITION }o--|| COMPANY : "Company Name"
  ME ||--o{ INVITATION : "Invitations.csv (sent / received)"
  INVITATION }o--o| PERSON : "profile URL"
  ME ||--o{ MESSAGE : "messages.csv"
  MESSAGE }o--|| CONVERSATION : "CONVERSATION ID"
  MESSAGE }o--o{ PERSON : "sender / recipient profile URL"
  ME ||--o{ ENDORSEMENT : "given / received"
  ENDORSEMENT }o--|| PERSON : "profile URL"
  ENDORSEMENT }o--|| SKILL : "Skill Name"
  ME ||--o{ SKILL : "Skills.csv"
  ME ||--o{ RECOMMENDATION : "given / received"
  RECOMMENDATION }o--|| PERSON : "name only"
  ME ||--o{ MEMBER_FOLLOW : "Member_Follows.csv"
  MEMBER_FOLLOW }o--|| PERSON : "name only"
  CONNECTION |o--|| PERSON : "is a"
  ME ||--o{ POST : "Shares.csv"
  ME ||--o{ COMMENT : "Comments.csv"
  ME ||--o{ REACTION : "Reactions.csv"
  ME ||--o{ SEARCH : "SearchQueries.csv"
  ME ||--o{ SAVED_JOB : "Jobs/Saved Jobs.csv"
  SAVED_JOB }o--|| COMPANY : "Company Name"
  ME ||--o{ JOB_APPLICATION : "Jobs/Job Applications.csv"
  JOB_APPLICATION }o--|| COMPANY : "Company Name"
  ME ||--o{ COMPANY_FOLLOW : "Company Follows.csv"
  COMPANY_FOLLOW }o--|| COMPANY : "Organization"
```"""


def main():
    files = C.list_files()
    known = known_columns()
    grouped = {f for _, fs in GROUPS for f in fs}
    groups = GROUPS + [("Account (columns only, never loaded for stats)", sorted(C.ACCOUNT_FILES & set(files)))]
    other = [f for f in files if f not in grouped and f not in C.ACCOUNT_FILES]
    if other:
        groups.append(("Other", other))

    doc = ["# Data model: LinkedIn full archive", "",
           "Generated by `src/pipeline/schema.py` from this export. Kinds are inferred from its values, "
           "so this file describes this account: it stays in `data/derived/`. LinkedIn's format for any "
           "account is the committed `reference/linkedin_data_model.md`.", "",
           "## Entities and joins", "",
           "Everything hangs off me. People link across files by **profile URL** where the file has "
           "one; recommendations, member follows and reviews have **names only**. Companies link only "
           "by **free-text name**. There are no links between other people (no who-knows-whom).", "",
           MERMAID, "",
           "Profile URLs are normalized to `in/<slug>` (`common.norm_url`) before joining.", "",
           "## Files and columns", "",
           "Kinds are inferred: date, url, number, category, text, free text, empty. They are a guess "
           "from this export's values, so a column with few rows can get a different kind than a "
           "similar column elsewhere. Join key marks columns used to link files. A column name can "
           "repeat where LinkedIn's own header repeats it.", ""]
    stats = ["# Data model stats (local only)", "",
             f"Generated by `src/pipeline/schema.py` from `{C.RAW.name}`"
             + (f" (exported {C.EXPORT_DATE})." if C.EXPORT_DATE else "."), ""]
    stats_rows = ["`Lines before header`: lines LinkedIn puts above a file's column header (such as the "
                  "Notes block in Connections.csv); the loader skips them.", "",
                  "| File | Rows | Lines before header | Date range |", "|---|---|---|---|"]

    for title, fs in groups:
        fs = [f for f in fs if f in files]
        if not fs:
            continue
        doc += [f"### {title}", ""]
        for f in fs:
            account = f in C.ACCOUNT_FILES
            acc_cols = C.account_header(f) if account else None
            df = pd.DataFrame(columns=acc_cols or []) if account else C.read(f)
            doc += [f"**`{f}`**", "", "| Column | Kind | Join key |", "|---|---|---|"]
            if account and acc_cols is None:
                doc.append("| (header not shown: the first line is not a multi-column header) | | |")
            show = allowed_columns(f, df.columns, account, known)
            dates = []
            for col in show:
                k = "(not inspected)" if account else kind(col, df[col])
                doc.append(f"| {label(col)} | {k} | {join_key(col)} |")
                if k == "date":
                    d = C.to_dt(df[col]).dropna()
                    if len(d):
                        dates.append((d.min(), d.max()))
            if len(df.columns) > len(show):
                doc.append(f"| ({len(df.columns) - len(show)} more, not shown: not a known LinkedIn header "
                           "and not unchanged in the pseudonymized copy) | | |")
            doc.append("")
            if account:  # first line only: preamble lines are not looked for
                stats_rows.append(f"| {f} | (account file, not counted) | - | |")
                continue
            pre = C.preamble_lines(f)
            rng = ""
            if dates:
                rng = f"{min(a for a, _ in dates):%Y-%m-%d} to {max(b for _, b in dates):%Y-%m-%d}"
            stats_rows.append(f"| {f} | {len(df)} | {pre} | {rng} |")

    # fill rates for the key people files
    stats += stats_rows + ["", "## Fill rates (non-empty share per column)", "",
                           "For the files that link people: connections, invitations, messages, "
                           "endorsements.", ""]
    for f in ["Connections.csv", "Invitations.csv", "messages.csv", "Endorsement_Received_Info.csv",
              "Endorsement_Given_Info.csv"]:
        if f not in files:
            continue
        df = C.read(f)
        stats += [f"**`{f}`**", "", "| Column | Filled |", "|---|---|"]
        for col in allowed_columns(f, df.columns, False, known):
            stats.append(f"| {label(col)} | {(df[col].str.strip() != '').mean():.0%} |")
        stats.append("")

    # join coverage: how many people in each file are connections (by profile URL)
    con = C.read("Connections.csv") if "Connections.csv" in files else pd.DataFrame(columns=["URL"])
    conn = {C.norm_url(u) for u in con.get("URL", [])} - {""}
    stats += ["## Join coverage by profile URL", "",
              "| Source | Distinct profile URLs | Of which connections | URL format normalizes |",
              "|---|---|---|---|"]
    sources = [("Invitations.csv", ["inviterProfileUrl", "inviteeProfileUrl"]),
               ("Endorsement_Received_Info.csv", ["Endorser Public Url"]),
               ("Endorsement_Given_Info.csv", ["Endorsee Public Url"]),
               ("messages.csv", ["SENDER PROFILE URL", "RECIPIENT PROFILE URLS"])]
    for f, cols in sources:
        if f not in files:
            continue
        df = C.read(f)
        raw_urls = [u.strip() for c in cols if c in df for v in df[c] for u in v.split(",") if u.strip()]
        normed = {C.norm_url(u) for u in raw_urls} - {""}
        ok = sum(1 for u in raw_urls if C.norm_url(u)) / max(len(raw_urls), 1)
        stats.append(f"| {f} | {len(normed)} | {len(normed & conn)} | {ok:.0%} |")

    # what this export has beyond the committed schema, for the owner to add there by hand
    new_files, new_cols = [], []
    for title, fs in groups:
        for f in fs:
            if f not in files:
                continue
            if f not in known[0]:
                new_files.append(f)
                continue
            cols = (C.account_header(f) or []) if f in C.ACCOUNT_FILES else list(C.header(f)[0])
            new_cols += [(f, label(c)) for c in allowed_columns(f, cols, f in C.ACCOUNT_FILES, known)
                         if label(c) not in known[0][f]]
    doc += ["## New compared with `reference/linkedin_data_model.md`", ""]
    if not C.SCHEMA.exists():
        doc.append("(`reference/linkedin_data_model.md` not found: nothing to compare.)")
    elif not new_files and not new_cols:
        doc.append("Nothing new: every file and shown column is in the committed schema.")
    else:
        doc += ["Add these to the committed schema by hand (and to `src/mock_utils/mock_export.py`, "
                "so the mock keeps covering it).", ""]
        doc += [f"- new file `{f}` (its columns are listed above)" for f in new_files]
        doc += [f"- `{f}`: new column `{c}`" for f, c in new_cols]
    doc.append("")

    C.DERIVED.mkdir(parents=True, exist_ok=True)
    (C.DERIVED / "data_model.md").write_text("\n".join(doc) + "\n", encoding="utf-8")
    (C.DERIVED / "data_model_stats.md").write_text("\n".join(stats) + "\n", encoding="utf-8")
    print(f"wrote {C.DERIVED / 'data_model.md'} and {C.DERIVED / 'data_model_stats.md'}"
          f" ({len(new_files)} files and {len(new_cols)} columns new compared with the committed schema)")


if __name__ == "__main__":
    main()
