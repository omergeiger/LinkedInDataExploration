"""Pseudonymize the LinkedIn export (CLAUDE.md, "Pseudonymization").

Reads data/raw/, writes:
  data/derived/pseudo/<same file names>   names -> codes; Claude may read these
  data/derived/pseudo/leak_report.md      aggregate leak check; Claude may read
  data/derived/private/code_table.csv     code -> name; Claude never reads
  data/derived/private/review_sample.md   20 messages, original vs pseudonymized; for me only

Codes are stable across runs: existing codes are kept, new people get new ones.
Account files (common.ACCOUNT_FILES) are not copied.

Run: .venv/bin/python -I src/pipeline/pseudonymize.py
"""
from __future__ import annotations

import fnmatch
import hashlib
import html
import random
import re
import sys
from collections import defaultdict
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))
import common as C  # noqa: E402
import hebrew as H  # noqa: E402

# ---------------------------------------------------------------- registry

# Names LinkedIn puts on senders it won't identify (closed accounts, out of network,
# sponsored). Not a person: such a sender gets a code per conversation (U + hash).
PLACEHOLDER_NAMES = {"linkedin member"}


def real_name(name: str) -> str:
    name = " ".join((name or "").split())
    return "" if name.casefold() in PLACEHOLDER_NAMES else name


def unknown_code(conversation_id: str) -> str:
    return "U" + hashlib.sha1(conversation_id.encode()).hexdigest()[:6]


MSG_FILES = ["messages.csv", "guide_messages.csv", "learning_coach_messages.csv",
             "learning_role_play_messages.csv"]
MSG_TEXT_COLS = ["CONVERSATION TITLE", "SUBJECT", "CONTENT"]
MSG_ID_COLS = ["CONVERSATION ID", "DATE"]   # typed values, left as they are
# Without these a message file can't be coded safely (participants, unnamed senders): it is
# skipped, not copied, and the leak report says so.
MSG_REQUIRED = ["CONVERSATION ID", "FROM"]


class Registry:
    def __init__(self, me_name: str):
        self.me = me_name.casefold()
        self.by_url: dict[str, str] = {}      # norm url -> key
        self.by_name: dict[str, set] = defaultdict(set)  # casefold name -> keys
        self.names: dict[str, str] = {}       # key -> display name
        self.urls: dict[str, set] = defaultdict(set)
        self.code: dict[str, str] = {}        # key -> code

    def add(self, name: str, url: str = "") -> str:
        name = real_name(name)
        u = C.norm_url(url)
        if not name and not u:
            return ""
        if u and u in self.by_url:
            key = self.by_url[u]
            if name and not self.names.get(key):
                self.names[key] = name
                self.by_name[name.casefold()].add(key)
            return key
        if u:
            key = f"url:{u}"
            self.by_url[u] = key
            self.urls[key].add(u)
        else:
            # name only: reuse an existing person with that exact name if unique
            hits = self.by_name.get(name.casefold(), set())
            if len(hits) == 1:
                return next(iter(hits))
            key = f"name:{name.casefold()}"
        if name:
            self.names.setdefault(key, name)
            self.by_name[name.casefold()].add(key)
        else:
            self.names.setdefault(key, "")
        return key

    def merge_name_only(self):
        """Fold name-only keys into a URL key with the same unique name."""
        for nm, keys in list(self.by_name.items()):
            url_keys = [k for k in keys if k.startswith("url:")]
            name_keys = [k for k in keys if k.startswith("name:")]
            if len(url_keys) == 1 and name_keys:
                for k in name_keys:
                    self.names.pop(k, None)
                self.by_name[nm] = set(url_keys)

    def assign_codes(self, table_path: Path):
        old = {}
        if table_path.exists():
            t = pd.read_csv(table_path, dtype=str, keep_default_na=False)
            old = dict(zip(t["key"], t["code"]))
        n = max([int(c[1:]) for c in old.values() if c.startswith("P")] + [0])
        for key in sorted(self.names):
            if self.names[key].casefold() == self.me and self.me:
                self.code[key] = "ME"
            elif key in old:
                self.code[key] = old[key]
            else:
                n += 1
                self.code[key] = f"P{n:04d}"
        rows = [{"code": self.code[k], "key": k, "name": self.names[k],
                 "urls": ";".join(sorted(self.urls.get(k, [])))} for k in sorted(self.names)]
        table_path.parent.mkdir(parents=True, exist_ok=True)
        pd.DataFrame(rows).to_csv(table_path, index=False)

    def code_for(self, name: str = "", url: str = "") -> str:
        u = C.norm_url(url)
        if u and u in self.by_url:
            return self.code.get(self.by_url[u], "")
        name = real_name(name)
        if name:
            keys = self.by_name.get(name.casefold(), set())
            codes = {self.code[k] for k in keys if k in self.code}
            if len(codes) == 1:
                return codes.pop()
            if codes:
                return "[NAME]"
        return "[NAME]" if (name or u) else ""


def split_people(names: str, urls: str) -> list[tuple[str, str]]:
    """Pair a comma-separated names field with its URLs field. URLs come with or without
    https:// (LinkedIn uses both), so the field is split on commas, not matched by scheme."""
    url_list = [u.strip() for u in (urls or "").split(",") if u.strip()]
    name_list = [n.strip() for n in (names or "").split(",") if n.strip()]
    if len(url_list) == len(name_list):
        return list(zip(name_list, url_list))
    if len(url_list) == 1:
        return [((names or "").strip(), url_list[0])]
    return [(n, "") for n in name_list] + [("", u) for u in url_list]


def build_registry() -> Registry:
    files = set(C.list_files())
    prof = C.read("Profile.csv") if "Profile.csv" in files else pd.DataFrame()
    me = (C.full_name(prof.iloc[0].get("First Name", ""), prof.iloc[0].get("Last Name", ""))
          if len(prof) else "")
    R = Registry(me)

    class Row(dict):              # a missing column reads as "" (exports differ by account)
        def __missing__(self, key):
            return ""

    def each(name):
        return [Row(r) for r in C.read(name).to_dict("records")] if name in files else []

    for r in each("Connections.csv"):
        R.add(C.full_name(r["First Name"], r["Last Name"]), r["URL"])
    for r in each("Notes.csv"):
        R.add(C.full_name(r["Connection First Name"], r["Connection Last Name"]),
              r["Connection Profile URL"])
    for r in each("Invitations.csv"):
        R.add(r["From"], r["inviterProfileUrl"])
        R.add(r["To"], r["inviteeProfileUrl"])
    for r in each("Endorsement_Received_Info.csv"):
        R.add(C.full_name(r["Endorser First Name"], r["Endorser Last Name"]), r["Endorser Public Url"])
    for r in each("Endorsement_Given_Info.csv"):
        R.add(C.full_name(r["Endorsee First Name"], r["Endorsee Last Name"]), r["Endorsee Public Url"])
    for f in MSG_FILES:
        for r in each(f):
            R.add(r.get("FROM", ""), r.get("SENDER PROFILE URL", ""))
            for n, u in split_people(r.get("TO", ""), r.get("RECIPIENT PROFILE URLS", "")):
                R.add(n, u)
    for f in ["Recommendations_Given.csv", "Recommendations_Received.csv"]:
        for r in each(f):
            R.add(C.full_name(r["First Name"], r["Last Name"]))
    for r in each("Member_Follows.csv"):
        R.add(r["FullName"])
    for r in each("Reviews.csv"):
        R.add(r.get("Reviewee", ""))
        R.add(r.get("Reviewer", ""))
    if me:
        R.add(me)
    R.merge_name_only()
    return R

# ---------------------------------------------------------------- text scrubbing

EMAIL = re.compile(r"[\w.+-]+@[\w-]+(\.[\w-]+)+")
URL = re.compile(r"(https?://|www\.)\S+", re.I)
# Links without a scheme: a domain with a path (example.org/page). A bare domain without a
# path stays (company names like "Booking.com"). Two kinds of domain ending count:
# - a common TLD, any case, after any label ("x.com/name", "Example.COM/page");
# - any other ending of 2-24 letters, all lowercase or all caps ("example.museum/page",
#   "EXAMPLE.MUSEUM/page"), when the label before it has 2+ characters and the ending is not
#   a file or language suffix. So "Node.js/React", "B.Sc/M.Sc" and "Sr.Manager/Lead" stay.
COMMON_TLDS = ("com|org|net|io|ai|co|il|edu|gov|dev|app|me|info|biz|uk|de|fr|eu|us|ca|au|in|ly|gl|"
               "gg|tv|to|sh|so|xyz|site|online|test|example")
NOT_TLDS = ("js|ts|jsx|tsx|mjs|py|rb|cs|cpp|java|kt|rs|php|md|txt|csv|json|xml|html|htm|css|pdf|"
            "doc|docx|xls|xlsx|ppt|pptx|png|jpg|jpeg|gif|svg|exe")
BARE_URL = re.compile(r"(?<![\w@/.-])(?:"
                      r"(?:[a-z0-9-]+\.)+(?:" + COMMON_TLDS + r")"
                      r"|(?:[a-z0-9-]+\.)*[a-z0-9-]{2,}\.(?!(?:" + NOT_TLDS + r")/)(?-i:[a-z]{2,24}|[A-Z]{2,24})"
                      r")/\S*", re.I)
PHONE = re.compile(r"(?<![\w/])\+?\d[\d\s().-]{7,}\d(?![\w/])")
TAG = re.compile(r"<[^>]+>")
DATE_LIKE = re.compile(r"\s*(19|20)\d{2}[-/.]\d{1,2}[-/.]\d{1,2}\b.*|\s*\d{1,2}[-/.]\d{1,2}[-/.](19|20)\d{2}\b.*")
DATE_HEAD = re.compile(r"\s*(?:(?:19|20)\d{2}[-/.]\d{1,2}[-/.]\d{1,2}|\d{1,2}[-/.]\d{1,2}[-/.](?:19|20)\d{2})\b")


def is_phone(m: str) -> bool:
    """At least 9 digits and not a date or date-time."""
    return len(re.sub(r"\D", "", m)) >= 9 and not DATE_LIKE.fullmatch(m)

HEBREW = re.compile(r"[֐-׿]")
TOKEN_RE = re.compile(r"[^\W\d_]{3,}", re.U)
# Common English words never treated as names, even when part of someone's name.
COMMON_WORDS = set("""
a about above after again against all am an and any are as at be because been before being below
between both but by can could did do does doing down during each few for from further had has have
having he her here hers herself him himself his how i if in into is it its itself just me more most
my myself no nor not now of off on once only or other our ours ourselves out over own same she should
so some such than that the their theirs them themselves then there these they this those through to
too under until up very was we were what when where which while who whom why will with would you
your yours yourself yourselves may might must shall also well back even still way new good great
best first last next many much never always ever often per via thanks thank hello dear regards
""".split())
# Self-introductions name people who may appear nowhere else in the export.
# "My name is X" always; "I'm X" / "This is X" only when a name-like boundary follows X
# ("I'm Hiring for", "This is Head of" are not names). Hebrew titles before the name are skipped.
_CAP = r"([A-Z][a-z]+(?:[ -][A-Z][a-z]+)?)"
INTRO_EN = re.compile(r"\b[Mm]y name is\s+" + _CAP + r"|\b(?:I'm|I’m|I am|[Tt]his is)\s+" + _CAP
                      + r"(?=\s*(?:[,.!–-]|from\b|at\b|with\b|and\b|here\b|$))")
INTRO_HE = re.compile(r"(?:שמי(?: הוא)?|קוראים לי|נעים מאוד,? אני)\s+(?:(?:פרופ|ד[\"״]?ר|דוקטור|עו[\"״]ד)['׳]?\s+)?"
                      r"([א-ת]{2,}['׳]?)(?![\"״])")
INTRO_HE_TITLE = r"(?:פרופ|ד[\"״]?ר|דוקטור|עו[\"״]ד)['׳]?"
INTRO_HE_COMMON = 2000   # Hebrew words this common are not taken for a name after "שמי"
SKIP_TOKENS = {"phd", "mba", "msc", "bsc", "cpa", "ceo", "cto", "cfo", "coo", "dr", "mr", "mrs",
               "ms", "prof", "eng", "the", "and", "she", "her", "him", "his", "they", "them"}


class Scrubber:
    def __init__(self, R: Registry):
        self.R = R
        self._tok_cache: dict[frozenset, re.Pattern | None] = {}
        self.context = ""                     # current file, for the replaced-words log
        self.replaced: dict[tuple, int] = defaultdict(int)   # (word, rule) -> count
        self.replaced_files: dict[tuple, set] = defaultdict(set)
        self.stop = COMMON_WORDS | SKIP_TOKENS
        # full names -> code (longest first, case-insensitive)
        full = {}
        for key, nm in R.names.items():
            if nm and len(nm) >= 4 and " " in nm:
                full.setdefault(nm.casefold(), set()).add(R.code[key])
        self.full_code = {k: (v.pop() if len(v) == 1 else "[NAME]") for k, v in full.items()}
        alts = sorted(self.full_code, key=len, reverse=True)
        self.full_re = re.compile(r"(?<!\w)(" + "|".join(map(re.escape, alts)) + r")(?!\w)",
                                  re.I) if alts else None
        # single name words per code (used only for people in the same conversation)
        self.tokens_of: dict[str, set] = defaultdict(set)
        for key, nm in R.names.items():
            for t in TOKEN_RE.findall(nm):
                if t.casefold() not in self.stop:
                    self.tokens_of[R.code[key]].add(t)
        self.kept_stop_tokens = sorted({t for nm in R.names.values() for t in TOKEN_RE.findall(nm)
                                        if t.casefold() in self.stop})
        self._cur: list | None = None          # per-text replacement log (for the review sample)
        self.last_logs: list[list] = []
        self.msg_logs: list[list] = []
        # Hebrew: consonant-skeleton index of every name part
        ref = C.HE_WORDS
        self.he_common_local = H.load_common(ref, 500)  # not hidden even for participants
        self.he_common_intro = H.load_common(ref, INTRO_HE_COMMON)
        self.he_first, self.he_last, self.he_part = (defaultdict(set) for _ in range(3))
        for key, nm in R.names.items():
            parts = [t for t in re.findall(r"[^\W\d_]{2,}", nm) if t.casefold() not in self.stop]
            for i, t in enumerate(parts):
                for sk in H.skeletons(t):
                    if H.length(sk) < 2:
                        continue
                    self.he_part[sk].add(R.code[key])
                    if i == 0:
                        self.he_first[sk].add(R.code[key])
                    if i == len(parts) - 1 and len(parts) > 1:
                        self.he_last[sk].add(R.code[key])

    @staticmethod
    def _token_re(tokens):
        if not tokens:
            return None
        alts = sorted(tokens, key=len, reverse=True)
        # case-sensitive: capitalized as in the name, or all caps
        forms = set()
        for t in alts:
            forms.add(re.escape(t))
            forms.add(re.escape(t.upper()))
            forms.add(re.escape(t[:1].upper() + t[1:].lower()))
        return re.compile(r"(?<!\w)(" + "|".join(sorted(forms, key=len, reverse=True)) + r")(?!\w)")

    def light(self, s: str) -> str:
        """Emails, phones, URLs (profile URLs -> code)."""
        if not s:
            return s

        def url_sub(m):
            c = self.R.code_for(url=m.group(0)) if C.norm_url(m.group(0)) else ""
            return c if c and c != "[NAME]" else "[URL]"
        s = EMAIL.sub(lambda m: self._log(m.group(0), "email/phone/link", "[EMAIL]"), s)
        s = URL.sub(lambda m: self._log(m.group(0), "email/phone/link", url_sub(m)), s)
        s = BARE_URL.sub(lambda m: self._log(m.group(0), "email/phone/link", "[URL]"), s)
        def phone_sub(m):
            t = m.group(0)
            if is_phone(t):
                return self._log(t, "email/phone/link", "[PHONE]")
            d = DATE_HEAD.match(t)   # a date first: a phone may follow it ("2027-01-15 415-555-0102")
            if d and d.end() < len(t):
                return t[:d.end()] + PHONE.sub(phone_sub, t[d.end():])
            return t
        s = PHONE.sub(phone_sub, s)
        return s

    def _full_names(self, s: str) -> str:
        if self.full_re:
            s = self.full_re.sub(lambda m: self._log(m.group(0), "full name",
                                 self.full_code.get(m.group(0).casefold(), "[NAME]")), s)
        return s

    def known_names(self, s: str, owner: bool = True) -> str:
        """Known full names (English and Hebrew): for columns that are not free text, so a name
        in a company, title or any other cell is hidden too. With owner, the
        owner's first or last name alone becomes ME as well, as in free text."""
        if not s:
            return s
        s = self._full_names(s)
        me = {"ME"} if owner and "ME" in self.tokens_of else set()
        if me:
            toks = frozenset(self.tokens_of["ME"])
            if toks not in self._tok_cache:
                self._tok_cache[toks] = self._token_re(toks)
            r = self._tok_cache[toks]
            if r:
                s = r.sub(lambda m: self._log(m.group(0), "owner name word", "ME"), s)
        return self.hebrew(s, me, "hebrew owner name word") if HEBREW.search(s) else s

    def names(self, s: str, participants: set[str] = frozenset()) -> str:
        if not s:
            return s
        s = self._full_names(s)
        for code in participants:
            toks = frozenset(self.tokens_of.get(code, set()))
            if toks not in self._tok_cache:
                self._tok_cache[toks] = self._token_re(toks)
            r = self._tok_cache[toks]
            if r:
                s = r.sub(lambda m, c=code: self._log(m.group(0), "conversation participant word", c), s)
        if HEBREW.search(s):
            s = self.hebrew(s, participants)
        return self.intro(s)

    def intro(self, s: str) -> str:
        """'My name is X', 'I'm X', 'שמי X': hide X unless it is a common word or a code."""
        def sub(m):
            g = next(i for i in range(1, (m.re.groups or 1) + 1) if m.group(i))
            name = m.group(g)
            if (name.split()[0].casefold() in self.stop or name.split()[0].endswith("ing")
                    or re.fullmatch(INTRO_HE_TITLE, name)):
                return m.group(0)
            if HEBREW.search(name) and any(self._common(name, stem, self.he_common_intro)
                                           for _, stem in H.word_forms(name.rstrip("'׳"))):
                return m.group(0)
            return (m.group(0)[:m.start(g) - m.start(0)] + self._log(name, "self-introduction", "[NAME]")
                    + m.group(0)[m.end(g) - m.start(0):])
        s = INTRO_EN.sub(sub, s)
        return INTRO_HE.sub(sub, s) if HEBREW.search(s) else s

    def _he_codes(self, word: str, index: dict) -> list[tuple[str, str, set]]:
        """[(prefix, stem, codes)] for each prefix reading of a Hebrew word."""
        out = []
        for prefix, stem in H.word_forms(word):
            codes = set()
            for sk in H.he_skeletons(stem):
                codes |= index.get(sk, set())
            if codes:
                out.append((prefix, stem, codes))
        return out

    def _common(self, word: str, stem: str, common: set) -> bool:
        return word.translate(H.FINALS) in common or stem.translate(H.FINALS) in common

    def hebrew(self, s: str, participants: set[str],
               part_rule: str = "hebrew conversation participant word") -> str:
        words = list(H.HEB_WORD.finditer(s))
        edits = []  # (start, end, replacement)
        used = set()
        # 1. full names: two adjacent words = first + last name of the same person
        for a, b in zip(words, words[1:]):
            if s[a.end():b.start()].strip() or a.start() in used:
                continue
            for pa, _, ca in self._he_codes(a.group(0), self.he_first):
                cb = set().union(*[c for p, _, c in self._he_codes(b.group(0), self.he_last) if p == ""] or [set()])
                both = ca & cb
                if both:
                    code = next(iter(both)) if len(both) == 1 else "[NAME]"
                    edits.append((a.start(), b.end(), pa + self._log(a.group(0) + " " + b.group(0),
                                                                     "hebrew full name", code)))
                    used |= {a.start(), b.start()}
                    break
        # 2. participants' name words (the "any name word" rule was dropped 2026-12-08)
        for w in words:
            if w.start() in used:
                continue
            word = w.group(0)
            for prefix, stem, codes in self._he_codes(word, self.he_part):
                mine = codes & participants
                if mine and not self._common(word, stem, self.he_common_local):
                    code = next(iter(mine)) if len(mine) == 1 else "[NAME]"
                    edits.append((w.start(), w.end(), prefix + self._log(word, part_rule, code)))
                    break
        for start, end, rep in sorted(edits, reverse=True):
            s = s[:start] + rep + s[end:]
        return s

    def _log(self, word: str, rule: str, repl: str) -> str:
        if self._cur is not None:
            self._cur.append((word, rule, repl))
        self.replaced[(word, rule)] += 1
        self.replaced_files[(word, rule)].add(self.context)
        return repl

    def write_replaced(self, path: Path):
        rows = [{"word": w, "rule": r, "count": n, "files": ";".join(sorted(self.replaced_files[(w, r)]))}
                for (w, r), n in self.replaced.items()]
        df = pd.DataFrame(rows, columns=["word", "rule", "count", "files"])
        df.sort_values(["count", "word"], ascending=[False, True]).to_csv(path, index=False)
        return df

    def full(self, texts: list[str], participants: list[set] | None = None) -> list[str]:
        participants = participants or [set()] * len(texts)
        # the owner takes part in every text of their own export
        me = {"ME"} if "ME" in self.tokens_of else set()
        out, self.last_logs = [], []
        for t, p in zip(texts, participants):
            self._cur = []
            out.append(self.names(self.light(clean_html(t)), set(p) | me))
            self.last_logs.append(self._cur)
        self._cur = None
        return out


def clean_html(s: str) -> str:
    if not s:
        return s
    return html.unescape(TAG.sub(" ", s)).replace("\xa0", " ").strip()

# ---------------------------------------------------------------- per-file rules

PERSON_COLS = {  # file -> [(new col, name cols, url col)]
    "Connections.csv": [("Person", ["First Name", "Last Name"], "URL")],
    "Notes.csv": [("Person", ["Connection First Name", "Connection Last Name"], "Connection Profile URL")],
    "Invitations.csv": [("From", ["From"], "inviterProfileUrl"), ("To", ["To"], "inviteeProfileUrl")],
    "Endorsement_Received_Info.csv": [("Endorser", ["Endorser First Name", "Endorser Last Name"], "Endorser Public Url")],
    "Endorsement_Given_Info.csv": [("Endorsee", ["Endorsee First Name", "Endorsee Last Name"], "Endorsee Public Url")],
    "Recommendations_Given.csv": [("Person", ["First Name", "Last Name"], None)],
    "Recommendations_Received.csv": [("Person", ["First Name", "Last Name"], None)],
    "Member_Follows.csv": [("Person", ["FullName"], None)],
    "Reviews.csv": [("Reviewee", ["Reviewee"], None), ("Reviewer", ["Reviewer"], None)],
}
TEXT_COLS = {
    "Invitations.csv": ["Message"], "Notes.csv": ["Note"],
    "Recommendations_Given.csv": ["Text"], "Recommendations_Received.csv": ["Text"],
    "Reviews.csv": ["Review Text"], "Comments.csv": ["Message"],
    "Shares.csv": ["ShareCommentary"], "SearchQueries.csv": ["Search Query"],
    "Rich_Media.csv": ["Media Description"], "Saved_Items.csv": ["savedItem"],
    "Learning.csv": ["Notes taken on videos (if taken)"],
    "Profile.csv": ["Summary", "Headline"],
    "Jobs/Job Applications.csv": ["Question And Answers"],
    "Jobs/Job Seeker Preferences.csv": ["Introduction Statement"],
    "LearningCoachMessages.csv": None,  # None = every column
    "Positions.csv": None, "Education.csv": None, "Events.csv": None, "Profile Summary.csv": None,
    "Job Applicant Saved Screening Question Responses.csv": None,
}
# Reviewed files with no free text about people: links, phones and emails scrubbed only.
LIGHT_ONLY = ["Ads Clicked.csv", "Company Follows.csv", "Hashtag_Follows.csv", "InstantReposts.csv",
              "LAN Ads Engagement.csv", "Languages.csv", "Reactions.csv", "SavedJobAlerts.csv", "Skills.csv",
              "Jobs/Saved Jobs*.csv", "Topical_profile_inferences_alpha.csv"]


def is_unknown(name: str) -> bool:
    """A file no rule covers (e.g. new in a later export): every column is scrubbed in full."""
    return not (name in TEXT_COLS or name in PERSON_COLS or name in MSG_FILES
                or any(fnmatch.fnmatch(name, pat) for pat in LIGHT_ONLY))


def text_cols_for(name: str, columns) -> list[str]:
    """Columns that get full name scrubbing; the rest get links, phones and emails only."""
    if is_unknown(name):
        return list(columns)
    cols = TEXT_COLS.get(name, [])
    return list(columns) if cols is None else cols
DROP_COLS = {
    "Connections.csv": ["Email Address"],
    "Profile.csv": ["First Name", "Last Name", "Maiden Name", "Address", "Birth Date", "Zip Code",
                    "Twitter Handles", "Websites", "Instant Messengers"],
    "Jobs/Job Applications.csv": ["Contact Email", "Contact Phone Number", "Resume Name"],
    "Jobs/Job Seeker Preferences.csv": ["Phone Number", "Commute Preference Starting Address"],
}


def pseudo_messages(df: pd.DataFrame, R: Registry, S: Scrubber) -> pd.DataFrame:
    out = df.copy()
    def code(n, u, cid):
        c = R.code_for(n, u)
        return unknown_code(cid) if not c and (n or "").strip() else c
    cids = df["CONVERSATION ID"].tolist()
    def col(c):  # an absent optional column reads as empty, row by row
        return df[c].tolist() if c in df else [""] * len(df)
    out["FROM"] = [code(n, u, cid) for n, u, cid in zip(col("FROM"), col("SENDER PROFILE URL"), cids)]
    out["TO"] = [";".join(code(n, u, cid) for n, u in split_people(n_, u_))
                 for n_, u_, cid in zip(col("TO"), col("RECIPIENT PROFILE URLS"), cids)]
    # participants per conversation
    part = defaultdict(set)
    for cid, f, t in zip(out["CONVERSATION ID"], out["FROM"], out["TO"]):
        part[cid] |= {c for c in [f, *t.split(";")] if c.startswith("P")}  # U-codes have no name
    parts = [part[c] for c in out["CONVERSATION ID"]]
    for col in MSG_TEXT_COLS:
        if col in out:
            out[col] = S.full(df[col].tolist(), parts)
            if col == "CONTENT":
                S.msg_logs = S.last_logs
    if "ATTACHMENTS" in out:
        out["ATTACHMENTS"] = [str(len([a for a in re.split(r"[,\s]+", a_) if a])) if a_ else "0"
                              for a_ in df["ATTACHMENTS"]]
    out = out.drop(columns=[c for c in ["SENDER PROFILE URL", "RECIPIENT PROFILE URLS"] if c in out])
    # other columns: emails, phones, links and known full names; ids and dates stay intact
    for col in out.columns:
        if col in MSG_ID_COLS:
            continue
        if col not in MSG_TEXT_COLS:
            out[col] = [S.known_names(S.light(v)) if isinstance(v, str) else v for v in out[col]]
    return out


def scrub_headers(columns, S: "Scrubber") -> list[str]:
    """Headers scrubbed for emails, phones, links and known full names (not single name words,
    the owner's included, so an ordinary header word stays); duplicates numbered."""
    out, seen = [], defaultdict(int)
    for h in (S.known_names(S.light(str(c)), owner=False) for c in columns):
        seen[h] += 1
        out.append(h if seen[h] == 1 else f"{h} ({seen[h]})")
    return out


def pseudo_file(name: str, df: pd.DataFrame, R: Registry, S: Scrubber) -> pd.DataFrame:
    """The pseudonymized copy. Every file's headers are scrubbed like its values at the end, so
    an unexpected header (a name, an email) never passes; LinkedIn's own headers are unchanged."""
    out = pseudo_messages(df, R, S) if name in MSG_FILES else pseudo_rows(name, df, R, S)
    out.columns = scrub_headers(out.columns, S)
    return out


def pseudo_rows(name: str, df: pd.DataFrame, R: Registry, S: Scrubber) -> pd.DataFrame:
    out = df.copy()
    if name == "Connections.csv" and "Email Address" in df:
        out["Has Email"] = (df["Email Address"].str.strip() != "").map({True: "yes", False: "no"})
    for new, ncols, ucol in PERSON_COLS.get(name, []):
        nm = [" ".join(df[c].iloc[i].strip() for c in ncols if c in df).strip() for i in range(len(df))]
        urls = df[ucol].tolist() if ucol and ucol in df else [""] * len(df)
        codes = [R.code_for(n, u) for n, u in zip(nm, urls)]
        out = out.drop(columns=[c for c in ncols + ([ucol] if ucol else []) if c in out])
        out[new] = codes
    out = out.drop(columns=[c for c in DROP_COLS.get(name, []) if c in out])
    text_cols = text_cols_for(name, out.columns)
    # the people a row is about count as participants of its text (lone first names hidden)
    subj = [c for c, _, _ in PERSON_COLS.get(name, []) if c in out]
    parts = [{v for v in vals if str(v).startswith("P")} for vals in zip(*(out[c] for c in subj))] if subj else None
    for col in out.columns:
        if col in text_cols:
            out[col] = S.full(out[col].tolist(), parts)
        else:  # not free text: links, phones, emails, and known full names
            out[col] = [S.known_names(S.light(v)) if isinstance(v, str) else v for v in out[col]]
    return out

# ---------------------------------------------------------------- leak check

def leak_report(R: Registry, S: Scrubber, outputs: dict[str, pd.DataFrame],
                skipped: dict[str, list[str]] | None = None, removed: list[str] | None = None) -> str:
    lines = ["# Pseudonymization leak report", "",
             "Counts only. Generated by `src/pipeline/pseudonymize.py`.", "",
             f"- People in the code table: {len(R.names)}",
             f"- Name tokens kept because they are common words: {len(S.kept_stop_tokens)}",
             f"- Message senders LinkedIn did not name (coded per conversation, U + hash): "
             f"{sum(df['FROM'].astype(str).str.startswith('U').sum() for f, df in outputs.items() if f in MSG_FILES and 'FROM' in df)}"
             f" messages",
             "", "| File | Column | Texts | Email left | Phone left | Full name left | "
             "Capitalized name-like token left | Texts with Hebrew |",
             "|---|---|---|---|---|---|---|---|"]
    name_tokens = {t for nm in R.names.values() for t in TOKEN_RE.findall(nm)}
    other_left = []  # full names left in columns that are not free text (expect none)
    for fname, df in outputs.items():
        cols = text_cols_for(fname, df.columns) if fname not in MSG_FILES else MSG_TEXT_COLS
        for i, col in enumerate(df.columns):
            if (S.full_re and S.full_re.search(str(col))) or EMAIL.search(str(col)):
                other_left.append(f"- `{fname}` / header of column {i + 1} (not shown)")
        if S.full_re:
            for col in df.columns:
                if col in cols:
                    continue
                n = sum(1 for v in df[col].tolist() if isinstance(v, str) and S.full_re.search(v))
                if n:
                    other_left.append(f"- `{fname}` / {col}: {n}")
        for col in cols:
            if col not in df:
                continue
            texts = [t for t in df[col].tolist() if t]
            if not texts:
                continue
            em = sum(bool(EMAIL.search(t)) for t in texts)
            ph = sum(1 for t in texts for m in PHONE.finditer(t) if is_phone(m.group(0)))
            fn = sum(bool(S.full_re.search(t)) for t in texts) if S.full_re else 0
            tok = sum(1 for t in texts if any(w in name_tokens and w[:1].isupper() for w in TOKEN_RE.findall(t)))
            heb = sum(bool(HEBREW.search(t)) for t in texts)
            lines.append(f"| {fname} | {col} | {len(texts)} | {em} | {ph} | {fn} | {tok} | {heb} |")
    lines += ["", "Full names left in headers or other columns (every header and column is checked; expect 0): "
              f"{len(other_left)} columns"] + other_left
    skipped = skipped or {}
    lines += ["", f"Message files skipped (a column needed to code people is missing; not copied): {len(skipped)}"]
    lines += [f"- `{f}`: no {', '.join(cols)}" for f, cols in sorted(skipped.items())]
    removed = removed or []
    lines += ["", f"Pseudo files from an earlier run removed (no source in this export): {len(removed)}"]
    lines += [f"- `{f}`" for f in removed]
    unknown = sorted(f for f in outputs if is_unknown(f))
    lines += ["", f"Files no rule covers (scrubbed in full; review them and add a rule): {len(unknown)}"]
    lines += [f"- `{f}`" for f in unknown]
    lines += ["", "Notes:",
              "- *Capitalized name-like token left*: texts that still contain a capitalized word that is "
              "part of some person's name. Single name words are hidden only for people in the same "
              "conversation (the \"any name word\" rules were dropped 2026-12-08), so this counts "
              "ordinary words that look like names as well as names of people outside the conversation.",
              "- *Texts with Hebrew*: Hebrew names are matched by consonant skeleton "
              "(src/lib/hebrew.py); names of one consonant (e.g. Eli, Avi) are not matched.", ""]
    return "\n".join(lines)


HIDDEN_TYPES = ["full name", "conversation participant word", "email/phone/link",
                "hebrew full name", "hebrew conversation participant word", "self-introduction"]


def lang(text: str) -> str:
    he = len(HEBREW.findall(text))
    lat = len(re.findall(r"[A-Za-z]", text))
    if he and he >= lat:
        return "Hebrew"
    return "Mixed" if he else "English"


def review_sample(raw: pd.DataFrame, pseudo: pd.DataFrame, logs: list[list], path: Path,
                  seed: int, n_hidden: int = 30, n_clean: int = 20):
    """Balanced sample: messages with replacements (spread over rule types) and without."""
    rng = random.Random(seed)
    rows = [i for i in range(len(raw)) if raw["CONTENT"].iloc[i].strip()]
    langs = {i: lang(clean_html(raw["CONTENT"].iloc[i])) for i in rows}
    hidden = [i for i in rows if logs[i]]
    clean = [i for i in rows if not logs[i]]
    by_type = {t: [i for i in hidden if any(r == t for _, r, _ in logs[i])] for t in HIDDEN_TYPES}
    for v in by_type.values():
        rng.shuffle(v)
    picked, why = [], {}
    while len(picked) < n_hidden and any(by_type.values()):
        for t in HIDDEN_TYPES:
            while by_type[t] and by_type[t][-1] in why:
                by_type[t].pop()
            if by_type[t] and len(picked) < n_hidden:
                i = by_type[t].pop()
                picked.append(i)
                why[i] = t
    en = [i for i in clean if langs[i] == "English"]
    he = [i for i in clean if langs[i] != "English"]
    rng.shuffle(en)
    rng.shuffle(he)
    half = n_clean // 2
    clean_pick = he[:half] + en[:n_clean - min(half, len(he))]
    clean_pick = clean_pick[:n_clean]

    def block(k, i, label):
        out = [f"### {k}. {label} - {langs[i]} (row {i})", "", "**Original**", "", "```",
               clean_html(raw["CONTENT"].iloc[i]), "```", "", "**Pseudonymized**", "", "```",
               pseudo["CONTENT"].iloc[i], "```", ""]
        if logs[i]:
            out += ["Replacements:", ""] + [f"- `{w}` -> `{rep}` ({r})" for w, r, rep in logs[i]] + [""]
        return out

    counts = pd.Series([r for i in rows for _, r, _ in logs[i]]).value_counts()
    out = ["# Review sample (for the account owner only; Claude never reads this file)", "",
           f"Seed {seed}. Re-draw with `.venv/bin/python -I src/pipeline/pseudonymize.py --seed N`.", "",
           f"Messages with text: {len(rows)}; with any replacement: {len(hidden)}; without: {len(clean)}.", "",
           "Replacements per rule across all messages:", ""]
    out += [f"- {r}: {c}" for r, c in counts.items()] + ["",
            "Check part 1 for over-hiding (words that are not names) and part 2 for missed names.", "",
            f"## Part 1: messages where something was hidden ({len(picked)})", "",
            "Picked round-robin across rule types; the heading names the rule it was picked for.", ""]
    for k, i in enumerate(picked, 1):
        out += block(k, i, why[i])
    out += [f"## Part 2: messages where nothing was hidden ({len(clean_pick)})", "",
            "Half Hebrew or mixed, half English. Any name here is a miss.", ""]
    for k, i in enumerate(clean_pick, 1):
        out += block(k, i, "nothing hidden")
    path.write_text("\n".join(out), encoding="utf-8")
    picked_types = pd.Series([why[i] for i in picked]).value_counts().to_dict()
    clean_langs = pd.Series([langs[i] for i in clean_pick]).value_counts().to_dict()
    print(f"review sample: {len(picked)} hidden {picked_types}; {len(clean_pick)} clean {clean_langs}")


def main():
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--seed", type=int, default=20261208, help="review sample seed")
    args = ap.parse_args()
    C.PSEUDO.mkdir(parents=True, exist_ok=True)
    C.PRIVATE.mkdir(parents=True, exist_ok=True)
    R = build_registry()
    R.assign_codes(C.PRIVATE / "code_table.csv")
    S = Scrubber(R)
    outputs, skipped = {}, {}
    for name in C.list_files():
        if name in C.ACCOUNT_FILES:
            continue
        df = C.read(name)
        dest = C.PSEUDO / name
        missing = [c for c in MSG_REQUIRED if c not in df] if name in MSG_FILES else []
        if missing:
            skipped[name] = missing
            dest.unlink(missing_ok=True)   # no stale copy from an earlier run
            print(f"skipped {name}: no {', '.join(missing)} column")
            continue
        S.context = name
        out = pseudo_file(name, df, R, S)
        dest.parent.mkdir(parents=True, exist_ok=True)
        out.to_csv(dest, index=False)
        outputs[name] = out
        if name == "messages.csv":
            review_sample(df, out, S.msg_logs, C.PRIVATE / "review_sample.md", args.seed)
    # no stale copies from an earlier run: a file gone from this export leaves the pseudo folder too
    removed = []
    for f in sorted(C.PSEUDO.rglob("*.csv")):
        rel = str(f.relative_to(C.PSEUDO))
        if rel not in outputs:
            f.unlink()
            if rel not in skipped:
                removed.append(rel)
    if "messages.csv" not in outputs:
        (C.PRIVATE / "review_sample.md").unlink(missing_ok=True)
    if removed:
        print(f"removed {len(removed)} pseudo files with no source in this export")
    rep = S.write_replaced(C.PRIVATE / "replaced_words.csv")
    (C.PSEUDO / "leak_report.md").write_text(leak_report(R, S, outputs, skipped, removed), encoding="utf-8")
    summary = rep.groupby("rule").agg(distinct_words=("word", "size"), replacements=("count", "sum"))
    print("replaced words by rule (counts only):")
    print(summary.to_string())
    print(f"pseudonymized {len(outputs)} files; people coded: {len(R.names)}")
    print(f"leak report: {C.PSEUDO / 'leak_report.md'}")


if __name__ == "__main__":
    main()
