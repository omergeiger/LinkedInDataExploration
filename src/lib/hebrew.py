"""Match names in Hebrew script by consonant skeleton (decided 2026-12-08).

A name (Latin or Hebrew script) and a Hebrew word are both reduced to consonant
skeletons, e.g. Dana -> D-N, דנה / דאנה -> D-N. Vowel letters are dropped (medial
ו and י may also be consonants, so both readings are tried), final forms equal
regular forms, and similar sounds share one class. This makes defective and full
spelling (כתיב חסר / מלא) match without listing them.
"""
from __future__ import annotations

import itertools
import re
from functools import lru_cache
from pathlib import Path

NIQQUD = re.compile(r"[֑-ׇ]")
FINALS = str.maketrans("ךםןףץ", "כמנפצ")
HEB_WORD = re.compile(r"[א-ת](?:[א-ת]|['׳](?=[א-ת]))*['׳]?")
HEB_CHAR = re.compile(r"[א-ת]")
# one- and two-letter prefixes (ו, ה, ב, ל, מ, ש, כ and common pairs)
PREFIXES = sorted(["ו", "ה", "ב", "ל", "מ", "ש", "כ", "וה", "וב", "ול", "ומ", "וש", "שה", "שב",
                   "של", "כש", "מה", "לה", "בה", "וכש", "ושה"], key=len, reverse=True)
HE_MAP = {"ב": "B", "ג": "G", "ד": "D", "ז": "Z", "ח": "K", "ט": "T", "כ": "K", "ל": "L",
          "מ": "M", "נ": "N", "ס": "S", "פ": "P", "צ": "TS", "ק": "K", "ר": "R", "ש": "S", "ת": "T"}
GERESH = {"ג": "J", "ז": "J", "צ": "CH"}
MAX_VARIANTS = 32


def _collapse(parts) -> str:
    out = []
    for p in parts:
        if p and (not out or out[-1] != p):
            out.append(p)
    return "-".join(out)


@lru_cache(maxsize=None)
def he_skeletons(word: str) -> frozenset[str]:
    """All consonant skeletons of a Hebrew-script word."""
    w = NIQQUD.sub("", word).translate(FINALS).replace("׳", "'")
    options: list[list[str]] = []
    i = 0
    while i < len(w):
        ch = w[i]
        if ch == "'":
            i += 1
            continue
        if ch in GERESH and i + 1 < len(w) and w[i + 1] == "'":
            options.append([GERESH[ch]])
            i += 2
            continue
        if ch in "אעה":
            pass
        elif ch == "ו":
            options.append(["B"] if i == 0 else ["", "B"])
            if i + 1 < len(w) and w[i + 1] == "ו":
                i += 1
        elif ch == "י":
            options.append(["Y"] if i == 0 else ["", "Y"])
            if i + 1 < len(w) and w[i + 1] == "י":
                i += 1
        elif ch in HE_MAP:
            options.append([HE_MAP[ch]])
        i += 1
    return frozenset(_expand(options))


# Latin: ordered multi-letter rules first
LAT_RULES = [
    ("tch", ["CH"]), ("sch", ["S"]), ("sh", ["S"]), ("ch", ["K", "CH"]), ("kh", ["K"]),
    ("tz", ["TS"]), ("ts", ["TS"]), ("th", ["T"]), ("ph", ["P"]), ("ck", ["K"]), ("zh", ["J"]),
    ("b", ["B"]), ("v", ["B"]), ("w", ["B"]), ("c", ["K", "S"]), ("d", ["D"]), ("f", ["P"]),
    ("g", ["G"]), ("h", ["", "K"]), ("j", ["J", "Y"]), ("k", ["K"]), ("l", ["L"]), ("m", ["M"]),
    ("n", ["N"]), ("p", ["P"]), ("q", ["K"]), ("r", ["R"]), ("s", ["S"]), ("t", ["T"]),
    ("x", ["K-S"]), ("z", ["Z", "TS"]),
]


def lat_skeletons(name: str) -> set[str]:
    """All consonant skeletons of a Latin-script name part."""
    w = name.lower()
    options: list[list[str]] = []
    i = 0
    while i < len(w):
        if w[i] == "y":
            options.append(["Y"] if i == 0 else ["", "Y"])
            i += 1
            continue
        for pat, out in LAT_RULES:
            if w.startswith(pat, i):
                options.append(out)
                i += len(pat)
                break
        else:
            i += 1  # vowels and anything else
    return _expand(options)


def _expand(options: list[list[str]]) -> set[str]:
    combos = itertools.islice(itertools.product(*options), MAX_VARIANTS) if options else [()]
    return {_collapse(sum((c.split("-") for c in combo), [])) for combo in combos} - {""}


def skeletons(part: str) -> set[str]:
    return he_skeletons(part) if HEB_CHAR.search(part) else lat_skeletons(part)


def length(skel: str) -> int:
    return skel.count("-") + 1 if skel else 0


def load_common(path: Path, top: int) -> set[str]:
    if not path.exists():
        return set()
    words = []
    for line in path.read_text(encoding="utf-8").splitlines()[:top]:
        if line.strip():
            words.append(line.split()[0].translate(FINALS))
    return set(words)


def word_forms(word: str) -> list[tuple[str, str]]:
    """(prefix, stem) candidates: the whole word, and the word minus a known prefix."""
    forms = [("", word)]
    for p in PREFIXES:
        if word.startswith(p) and len(word) - len(p) >= 2:
            forms.append((p, word[len(p):]))
    return forms
