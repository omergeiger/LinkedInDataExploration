"""One command for everything: find the export, unzip it, pseudonymize, analyze, back up,
and write a start page, data/derived/index.md.

Run: ./run.sh                       sets up Python once, then runs this
     ./run.sh --mock                same, on the invented mock export shipped in data_mock/raw/
     .venv/bin/python -I src/pipeline/run.py [--no-backup] [--mock]

Drop the LinkedIn zip in data/raw/ as downloaded. The newest "Complete" archive wins over
the early "Basic" one; it is unzipped once to data/raw/export_<YYYY-MM-DD>/ and the zip is
left untouched. A folder the browser already unzipped is used too. With LINKEDIN_EXPORT
set (mock exports), that folder is used as is and nothing is unzipped.

--mock is the counterpart: data_mock/raw/ holds the mock zip, data_mock/derived/ the output.
Each mock run starts clean (both are unzipped and written afresh), never touches data/,
and never backs up. A mock zip carries MOCK_EXPORT.txt: the run stops when it finds one in
data/raw/, and when data_mock/raw/ holds a zip without it, so the two never mix.

The pipeline stops if pseudonymizing fails, so nothing runs on half-scrubbed data; when
one analysis fails, the others still run. Output: counts and file paths only.
"""
from __future__ import annotations

import argparse
import datetime as dt
import os
import re
import shutil
import stat
import subprocess
import sys
import time
import zipfile
from pathlib import Path, PurePosixPath

sys.dont_write_bytecode = True
MOCK = "--mock" in sys.argv[1:]
MOCK_DIR = Path(__file__).resolve().parents[2] / "data_mock"
if MOCK:   # before common is imported: it fixes the output folder on import
    os.environ.pop("LINKEDIN_EXPORT", None)
    os.environ["LINKEDIN_DERIVED"] = str(MOCK_DIR / "derived")
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))
import common as C  # noqa: E402

SRC = C.REPO / "src"
DROP = C.REPO / "data" / "raw"
MOCK_DROP = MOCK_DIR / "raw"
MOCK_MARKER = "MOCK_EXPORT.txt"   # in every mock zip (src/mock_utils/mock_export.py), never in a real one
CUTOFF = "2026-12-20"         # LinkedIn drops connections' email, company and title from then on
STEP_TAIL_LINES = 15           # lines of a failing step's output to show
MARKER = ".from_zip"           # in an unzipped export: the zip it came from
STEPS = [  # (script, what it does, the run stops if it fails)
    ("pipeline/pseudonymize", "Pseudonymize: people become codes, names and contacts removed", True),
    ("pipeline/schema", "Data model: files, columns, fill rates", False),
    ("pipeline/people", "Private people file (real names, for you only)", False),
    ("analysis/eda", "Overview report and charts", False),
    ("analysis/inbox", "Inbox: conversations waiting on you", False),
    ("analysis/ties", "Ties: strong, dormant and active contacts", False),
    ("analysis/job_search", "Job search: searches, saved jobs, who you know there", False),
]
REPORTS = [  # (path under data/derived, what it is)
    ("eda/report.md", "Overview: network, activity, messages, invitations, endorsements, jobs"),
    ("analysis/inbox.md", "Conversations waiting on you, unanswered messages, reply patterns"),
    ("analysis/ties.md", "Dormant strong ties, active ties, connections ever messaged"),
    ("analysis/job_search.md", "Searches, saved jobs vs applications, who you know at target companies"),
    ("data_model.md", "Which files and columns your export has"),
    ("data_model_stats.md", "Rows, fill rates, how the files join"),
    ("pseudo/leak_report.md", "How well names and contacts were removed (counts)"),
]
PRIVATE_FILES = [  # under data/derived/private: real names, for the owner only
    ("people.md", "who you know at your top companies and target companies"),
    ("review_sample.md", "50 messages before and after pseudonymizing, to check by eye"),
    ("replaced_words.csv", "every word that was replaced, and by which rule"),
    ("code_table.csv", "which code is which person"),
]
LEAK_LINES = ("- People in the code table:", "Full names left in headers or other columns",
              "Message files skipped")
LEAK_NAME_LIKE = "Capitalized name-like token left"   # a leak report column
LEAK_FILES_SHOWN = 3   # files named in the start page's name-like line
HEBREW = re.compile(r"[֐-׿]")
ZIP_DATE = re.compile(r"(\d{2})-(\d{2})-(\d{4})")   # LinkedIn names zips ..._MM-DD-YYYY.zip


class Unsafe(Exception):
    """A zip entry that would land outside its folder."""


class WrongFolder(Exception):
    """A mock export in data/raw/, or a real one in data_mock/raw/."""


def is_mock_zip(zpath: Path) -> bool:
    with zipfile.ZipFile(zpath) as z:
        return any(PurePosixPath(n).name == MOCK_MARKER for n in z.namelist())


# ------------------------------------------------------------------ finding the export

def zip_date(p: Path) -> str:
    m = ZIP_DATE.search(p.name)
    if m:
        return f"{m[3]}-{m[1]}-{m[2]}"
    return dt.date.fromtimestamp(p.stat().st_mtime).isoformat()


def pick_zip(drop: Path) -> Path | None:
    """The newest Complete archive, else the newest zip of any kind."""
    zips = [p for p in drop.glob("*.zip") if p.is_file()]
    if not zips:
        return None
    return max(zips, key=lambda p: ("complete" in p.name.lower(), zip_date(p), p.stat().st_mtime))


def check_entries(z: zipfile.ZipFile) -> None:
    for info in z.infolist():
        name = info.filename.replace("\\", "/")
        parts = PurePosixPath(name).parts
        if name.startswith("/") or ".." in parts or (parts and ":" in parts[0]):
            raise Unsafe(f"an entry points outside the folder ({len(name)} characters)")
        if stat.S_ISLNK(info.external_attr >> 16):
            raise Unsafe("the zip holds a symbolic link")


def safe_extract(zpath: Path, dest: Path) -> None:
    """Unzip to a hidden temporary folder, then move it into place, so an interrupted run
    never leaves a half export that looks complete. One top folder in the zip is flattened."""
    tmp = dest.with_name(f".partial_{dest.name}")
    shutil.rmtree(tmp, ignore_errors=True)
    with zipfile.ZipFile(zpath) as z:
        check_entries(z)
        tmp.mkdir(parents=True)
        z.extractall(tmp)
    shutil.rmtree(tmp / "__MACOSX", ignore_errors=True)
    entries = list(tmp.iterdir())
    if len(entries) == 1 and entries[0].is_dir() and not any(tmp.glob("*.csv")):
        top = entries[0]
        for child in list(top.iterdir()):
            child.rename(tmp / child.name)
        top.rmdir()
    (tmp / MARKER).write_text(zpath.name + "\n", encoding="utf-8")
    if dest.exists():
        shutil.rmtree(dest)
    tmp.rename(dest)


def adopt_unzipped(drop: Path) -> list[str]:
    """A folder the browser unzipped (named like the zip) becomes export_<date>/."""
    notes = []
    for d in sorted(drop.iterdir()):
        if not d.is_dir() or d.name.startswith(("export_", ".")) or "linkedindataexport" not in d.name.lower():
            continue
        if not any(d.rglob("*.csv")):
            continue
        target = drop / f"export_{zip_date(d)}"
        if target.exists():
            notes.append(f"An unzipped folder was left as is: export_{zip_date(d)} already exists.")
            continue
        d.rename(target)
        notes.append(f"Using the folder your browser unzipped, renamed to {target.name}.")
    return notes


def prepare_export(drop: Path) -> list[str]:
    """Unzip the right archive in the drop folder, if needed. Returns notes for the user."""
    if not drop.is_dir():
        return []
    notes = adopt_unzipped(drop)
    zpath = pick_zip(drop)
    if zpath is None:
        return notes
    if is_mock_zip(zpath):
        raise WrongFolder(f"{zpath.name} is the invented mock export. Remove it from {drop.name}/ "
                          "and run ./run.sh --mock instead; data/raw/ is for your own export only.")
    if "basic" in zpath.name.lower():
        notes.append("This is the Basic archive LinkedIn sends first. The Complete one (messages, "
                     "activity and more) follows within about a day: drop it here and run again.")
    dest = drop / f"export_{zip_date(zpath)}"
    marker = dest / MARKER
    if dest.is_dir() and (not marker.exists() or marker.read_text(encoding="utf-8").strip() == zpath.name):
        notes.append(f"Export already unzipped in {dest.name}.")
        return notes
    safe_extract(zpath, dest)
    notes.append(f"Unzipped the archive to {dest.name} (the zip is left as is).")
    return notes


def prepare_mock(drop: Path, derived: Path) -> Path:
    """Unzip the mock zip afresh and clear the earlier mock output. Returns the export folder."""
    zpath = pick_zip(drop) if drop.is_dir() else None
    if zpath is None:
        raise FileNotFoundError(f"No mock zip in {drop}. Rebuild it: "
                                ".venv/bin/python -I src/mock_utils/make_mock_zip.py")
    if not is_mock_zip(zpath):
        raise WrongFolder(f"{zpath.name} is not the mock export. A real LinkedIn export belongs in "
                          "data/raw/ (run ./run.sh); move it there and keep data_mock/raw/ for the mock.")
    for old in drop.glob("export_*"):
        if old.is_dir():
            shutil.rmtree(old)
    shutil.rmtree(derived, ignore_errors=True)
    dest = drop / f"export_{zip_date(zpath)}"
    safe_extract(zpath, dest)
    return dest


def export_notes(files: list[str]) -> list[str]:
    """Pre-run notes from the export itself: cutoff and Hebrew. Counts and yes/no only."""
    notes = []
    if "Connections.csv" in files:
        cols, _ = C.header("Connections.csv")
        if "Company" in cols:
            if not MOCK:
                notes.append("Connections include company and title (an export made before "
                             f"{CUTOFF}): keep this zip, it can't be downloaded again with them.")
        else:
            notes.append("Connections have no company or title (exports from "
                         f"{CUTOFF} on): the company sections will be skipped.")
    else:
        notes.append("No Connections.csv in this export: the network sections will be skipped.")
    if not C.HE_WORDS.exists() and "messages.csv" in files:
        text = (C.RAW / "messages.csv").read_text(encoding="utf-8-sig", errors="replace")
        if HEBREW.search(text):
            notes.append("Your messages contain Hebrew, and the Hebrew word list that ships with "
                         "the repo (reference/he_50k.txt) is missing: restore it from git so "
                         "common Hebrew words aren't mistaken for names.")
    return notes


# ------------------------------------------------------------------ running

def run_step(script: str) -> tuple[bool, float, str]:
    env = dict(os.environ, MPLBACKEND="Agg")
    t = time.time()
    if os.environ.get("LINKEDIN_TEST_FAIL_STEP") == script:   # check_mock.py only
        return False, 0.0, "made to fail for a test (LINKEDIN_TEST_FAIL_STEP)"
    r = subprocess.run([sys.executable, "-I", "-B", str(SRC / f"{script}.py")], env=env,
                       capture_output=True, text=True)
    out = (r.stdout + r.stderr).strip().splitlines()
    return r.returncode == 0, time.time() - t, "\n".join(out[-STEP_TAIL_LINES:])


def backup(skip: bool) -> list[str]:
    if MOCK:
        return ["Skipped: a mock run (the backup covers data/ only)."]
    if skip:
        return ["Skipped (--no-backup)."]
    if any(os.environ.get(v) for v in ("LINKEDIN_EXPORT", "LINKEDIN_DERIVED")):
        return ["Skipped: LINKEDIN_EXPORT or LINKEDIN_DERIVED points elsewhere; the backup covers data/ only."]
    config = Path(os.environ.get("LINKEDIN_BACKUP_CONFIG", C.REPO / "data" / "owner" / "backup.toml"))  # as backup.py
    if not config.exists():
        return ["Not set up. Your export in data/raw/ is the only copy; if it predates the "
                f"{CUTOFF} cutoff it can't be downloaded again. Set up a backup: README, 'Backing up'."]
    r = subprocess.run([sys.executable, "-I", "-B", str(SRC / "pipeline/backup.py")],
                       capture_output=True, text=True)
    lines = (r.stdout + r.stderr).strip().splitlines()
    return lines[-3:] or ["Backup gave no output."]


# ------------------------------------------------------------------ start page

def skipped_lines() -> list[str]:
    out = []
    for rel, _ in REPORTS[:4]:
        p = C.DERIVED / rel
        if not p.exists():
            continue
        for line in p.read_text(encoding="utf-8").splitlines():
            if "skipped" in line.lower():
                out.append(f"- `{rel}`: {line.lstrip('-_* ').rstrip('_*')}")
    return out


def leak_summary() -> list[str]:
    p = C.PSEUDO / "leak_report.md"
    if not p.exists():
        return ["- No leak report: pseudonymizing did not finish."]
    text = p.read_text(encoding="utf-8").splitlines()
    lines = [ln for ln in text if ln.startswith(LEAK_LINES)]
    out = [ln if ln.startswith("- ") else f"- {ln}" for ln in lines]
    flagged = name_like_counts(text)
    if flagged:
        total = sum(flagged.values())
        where = ", ".join(f"`{f}` {n}" for f, n in sorted(flagged.items(), key=lambda kv: (-kv[1], kv[0]))
                          [:LEAK_FILES_SHOWN])
        more = "" if len(flagged) <= LEAK_FILES_SHOWN else f" and {len(flagged) - LEAK_FILES_SHOWN} more files"
        out.append(f"- Texts that still hold a capitalized word from someone's name: {total} ({where}{more}; "
                   "by column in the leak report). Often an ordinary word (Will, Grace) or a first name "
                   "alone of someone outside the conversation, which the rules leave on purpose. The private "
                   "review sample shows messages only; for other files, read the flagged column in their "
                   "copy in `pseudo/`.")
    return out


def name_like_counts(lines: list[str]) -> dict[str, int]:
    """Per file, the sum of the leak report's 'Capitalized name-like token left' column (nonzero only)."""
    head = next((ln for ln in lines if ln.startswith("| File |")), "")
    cols = [c.strip() for c in head.strip("|").split("|")]
    if LEAK_NAME_LIKE not in cols:
        return {}
    i, per_file = cols.index(LEAK_NAME_LIKE), {}
    for ln in lines:
        cells = [c.strip() for c in ln.strip("|").split("|")]
        if ln.startswith("|") and len(cells) == len(cols) and cells[i].isdigit() and int(cells[i]):
            per_file[cells[0]] = per_file.get(cells[0], 0) + int(cells[i])
    return per_file


def write_index(export: str, results: list[tuple[str, str, str]], notes: list[str],
                backup_lines: list[str]) -> Path:
    if MOCK:
        R = ["# Mock LinkedIn data", "",
             f"Made by `./run.sh --mock` from `{export}`, the mock export shipped in `data_mock/raw/`. "
             "Every name, company, date and message is invented. People appear as codes (P0042; "
             "the mock owner is ME). For your own data: put LinkedIn's zip in `data/raw/` and run "
             "`./run.sh`.", ""]
    else:
        R = ["# Your LinkedIn data", "",
             f"Made by `./run.sh` from `{export}`. People appear as codes (P0042; you are ME).", ""]
    R += [
         "## Reports", "", "| Report | What it shows |", "|---|---|"]
    R += [f"| [{rel}]({rel}) | {what} |" for rel, what in REPORTS if (C.DERIVED / rel).exists()]
    charts = sorted(C.EDA.glob("*.png"))
    if charts:
        R += ["", "Charts: " + ", ".join(f"[{p.stem.replace('_', ' ')}](eda/{p.name})" for p in charts)]
    R += ["", "## Steps", "", "| Step | Result |", "|---|---|"]
    R += [f"| {what} | {result} |" for _, what, result in results]
    if notes:
        R += ["", "## About this export", ""] + [f"- {n}" for n in notes]
    skipped = skipped_lines()
    if skipped:
        R += ["", "## Sections skipped", "", "Missing data in this export, not errors:", ""] + skipped
    R += ["", "## Check the pseudonymization", "",
          "Before you ask Claude about your data, check how well names were removed. The reports "
          "themselves stay on this machine: never commit or publish them. Counts, from "
          "[the leak report](pseudo/leak_report.md):", ""] + leak_summary()
    if MOCK:
        R += ["", "With your own data these hold real names; here the names are invented. "
              "In `data_mock/derived/private/`:", ""]
    else:
        R += ["", "Then read these yourself. They hold real names, so they stay in "
              "`data/derived/private/`, which Claude never reads:", ""]
    R += [f"- `private/{name}`: {what}" for name, what in PRIVATE_FILES if (C.PRIVATE / name).exists()]
    R += ["", "## Backup", ""] + [f"- {ln}" for ln in backup_lines]
    R += ["", "## Next", "",
          "- Start with [the overview](eda/report.md).",
          "- Ask Claude Code questions about your data. It reads the pseudonymized copies and "
          "these reports only; `src/pipeline/reveal.py <code>` shows one name, and asks you each time.",
          "- A new export: drop its zip in `data/raw/` and run `./run.sh` again."]
    out = C.DERIVED / "index.md"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("\n".join(R) + "\n", encoding="utf-8")
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--no-backup", action="store_true", help="skip the backup this time")
    ap.add_argument("--mock", action="store_true",
                    help="run on the invented mock export in data_mock/raw/, output to data_mock/derived/")
    a = ap.parse_args()

    notes: list[str] = []
    if MOCK:
        try:
            os.environ["LINKEDIN_EXPORT"] = str(prepare_mock(MOCK_DROP, C.DERIVED))
        except (FileNotFoundError, WrongFolder) as e:
            print(f"Stopped: {e}")
            return 1
        except (Unsafe, zipfile.BadZipFile) as e:
            print(f"Stopped: the mock zip can't be unzipped safely: {e}. Rebuild it with make_mock_zip.py.")
            return 1
        notes.append("The invented mock export: nothing here is about a real person.")
    elif not os.environ.get("LINKEDIN_EXPORT"):
        try:
            notes += prepare_export(DROP)
        except WrongFolder as e:
            print(f"Stopped: {e}")
            return 1
        except (Unsafe, zipfile.BadZipFile) as e:
            print(f"Stopped: the zip in data/raw/ can't be unzipped safely: {e}. Download it again.")
            return 1
        if (C.RAW / MOCK_MARKER).exists():
            print(f"Stopped: {C.RAW.name} in data/raw/ is the invented mock export. Remove it and "
                  "run ./run.sh --mock instead; data/raw/ is for your own export only.")
            return 1
    if not C.RAW.is_dir() or not any(C.RAW.rglob("*.csv")):
        print("No LinkedIn export found. Request it (README, 'Quick start'), put the zip in "
              "data/raw/, and run again.")
        return 1
    files = C.list_files()
    notes += export_notes(files)
    print(f"Export: {C.RAW.name} ({len(files)} CSV files)")
    for n in notes:
        print(f"  {n}")

    results, failed = [], 0
    for i, (script, what, required) in enumerate(STEPS, 1):
        print(f"[{i}/{len(STEPS)}] {what} ... ", end="", flush=True)
        ok, secs, tail = run_step(script)
        print(f"done ({secs:.0f}s)" if ok else "FAILED")
        results.append((script, what, "done" if ok else "failed"))
        if not ok:
            failed += 1
            print("\n".join(f"    {ln}" for ln in tail.splitlines()))
            if required:
                print("Stopped: nothing else runs on data that may not be fully pseudonymized.")
                results += [(s, w, "not run") for s, w, _ in STEPS[i:]]
                break

    backup_lines = backup(a.no_backup)
    print("Backup: " + " ".join(backup_lines))
    index = write_index(C.RAW.name, results, notes, backup_lines)
    shown = index.relative_to(C.REPO) if index.is_relative_to(C.REPO) else index
    print(f"\n{len(STEPS) - failed} of {len(STEPS)} steps done. Open {shown}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
