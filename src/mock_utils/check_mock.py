"""Run the whole pipeline on mock exports and check the privacy and robustness guarantees.

Mock data only: each run
uses its own temporary export and output folders (LINKEDIN_EXPORT, LINKEDIN_DERIVED), so the
owner's data/ is never read or written. One check runs ./run.sh --mock for real: it rewrites
data_mock/derived/ (invented data, gitignored).

Run: .venv/bin/python -I src/mock_utils/check_mock.py      exit 0 when every check passes
"""
from __future__ import annotations

import csv
import io
import json
import os
import re
import subprocess
import sys
import tempfile
import tomllib
import zipfile
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
SCHEMA = REPO / "reference/linkedin_data_model.md"   # LinkedIn's format, committed
PY = sys.executable
STEPS = ["pipeline/pseudonymize", "pipeline/schema", "pipeline/people",
         "analysis/eda", "analysis/inbox", "analysis/ties", "analysis/job_search"]
results: list[tuple[bool, str]] = []


def check(ok: bool, what: str) -> None:
    results.append((bool(ok), what))


def make_export(tmp: Path, label: str, *flags: str) -> tuple[Path, list[str]]:
    out = tmp / f"{label}-mock"
    subprocess.run([PY, "-I", str(REPO / "src/mock_utils/mock_export.py"), "--out", str(out), *flags],
                   check=True, capture_output=True, text=True)
    export = tmp / label / "export_2027-01-15"
    export.mkdir(parents=True)
    with zipfile.ZipFile(next(out.glob("*.zip"))) as z:
        z.extractall(export)
    names = [n for n in (out / "names_to_hide.txt").read_text(encoding="utf-8").splitlines() if n]
    return export, names


def copy_export(export: Path, label: str) -> Path:
    """An independent copy of a mock export, to edit for one fixture."""
    out = export.parent.parent / label / export.name
    out.mkdir(parents=True)
    for f in export.rglob("*"):
        if f.is_file():
            (out / f.relative_to(export)).parent.mkdir(parents=True, exist_ok=True)
            (out / f.relative_to(export)).write_bytes(f.read_bytes())
    return out


def read_rows(path: Path) -> list[list[str]]:
    return list(csv.reader(io.StringIO(path.read_text(encoding="utf-8-sig"))))


def write_rows(path: Path, rows: list[list[str]]) -> None:
    buf = io.StringIO()
    csv.writer(buf).writerows(rows)
    path.write_text(buf.getvalue(), encoding="utf-8")


def run(export: Path, derived: Path, label: str) -> None:
    env = dict(os.environ, LINKEDIN_EXPORT=str(export), LINKEDIN_DERIVED=str(derived),
               MPLBACKEND="Agg", MPLCONFIGDIR=str(derived.parent / "mpl"))
    for step in STEPS:
        r = subprocess.run([PY, "-I", str(REPO / f"src/{step}.py")], env=env, capture_output=True, text=True)
        check(r.returncode == 0, f"{label}: {step} exits 0" + ("" if r.returncode == 0 else
                                                              f" (got {r.returncode}: {r.stderr.strip()[-200:]})"))


def readable(derived: Path) -> str:
    """Everything Claude may read: pseudo copies, reports, the data model."""
    parts = []
    for sub in ["pseudo", "eda", "analysis"]:
        for f in (derived / sub).rglob("*"):
            if f.suffix in (".csv", ".md"):
                parts.append(f.read_text(encoding="utf-8", errors="replace"))
    for f in ["data_model.md", "data_model_stats.md"]:
        if (derived / f).exists():
            parts.append((derived / f).read_text(encoding="utf-8"))
    return "\n".join(parts)


def no_names(text: str, names: list[str], label: str) -> None:
    left = [n for n in names if n in text]
    check(not left, f"{label}: none of {len(names)} invented names in what Claude may read"
                    + (f" ({len(left)} found)" if left else ""))


def check_app(derived: Path, names: list[str], label: str, names_shown: bool,
              says: tuple[str, ...] = ()) -> None:
    """Render the app headless on a mock output (src/mock_utils/app_probe.py): every tab
    without an error, no name with real names off, names with them on (when the output
    has people to name), and each text in `says` shown somewhere."""
    env = dict(os.environ, LINKEDIN_DERIVED=str(derived), MPLBACKEND="Agg",
               MPLCONFIGDIR=str(derived.parent / "mpl"))
    r = subprocess.run([PY, "-I", str(REPO / "src/mock_utils/app_probe.py")], env=env,
                       capture_output=True, text=True)
    try:
        got = json.loads(r.stdout)
    except ValueError:
        check(False, f"{label} app: renders (got {r.returncode}: {r.stderr.strip()[-300:]})")
        return
    off, on = got["off"], got["on"]
    check(not off["exceptions"] and not on["exceptions"] and off["tabs"] == on["tabs"] == 7,
          f"{label} app: every tab renders without an error, names off and on"
          + "".join(f" ({e[:200]})" for e in off["exceptions"] + on["exceptions"]))
    no_names(off["text"], names, f"{label} app, real names off")
    if names_shown:
        check(any(n in on["text"] for n in names) and "Real names are shown" in on["text"],
              f"{label} app: real names on shows names and a warning")
    for text in says:
        check(text in off["text"], f"{label} app: says '{text}'")


def model_columns(path: Path) -> dict[str, list[str]]:
    """File -> column names, in order, from a data model (the committed schema or a generated one)."""
    out: dict[str, list[str]] = {}
    cur = None
    for line in path.read_text(encoding="utf-8").splitlines():
        m = re.fullmatch(r"\*\*`(.+)`\*\*", line.strip())
        if m:
            cur = out.setdefault(m.group(1), [])
        elif cur is not None and line.startswith("| ") and not line.startswith(("| Column", "| (")):
            cur.append(line.split("|")[1].strip())
    return out


def check_model(derived: Path) -> None:
    """The data model rebuilt from the full mock names the same files and columns, in the same
    order, as the committed one. Names only: kinds come from the values and differ on a small mock."""
    model = (derived / "data_model.md").read_text(encoding="utf-8")
    want, got = model_columns(SCHEMA), model_columns(derived / "data_model.md")
    check(set(got) == set(want), "data model: the mock covers every file of reference/linkedin_data_model.md and no other"
          + (f" (missing {sorted(set(want) - set(got))}, extra {sorted(set(got) - set(want))})"
             if set(got) != set(want) else ""))
    off = sorted(f for f in set(want) & set(got) if want[f] != got[f])
    check(not off, "data model: every file has the committed columns, in the same order"
          + (f" (differs: {off})" if off else ""))
    check("Nothing new: every file and shown column is in the committed schema." in model,
          "data model: the full mock has nothing new compared with the committed schema")


def check_owner_examples() -> None:
    """The invented owner's files in data_mock/owner/ are the examples a new owner copies."""
    owner = REPO / "data_mock/owner"
    try:
        cfg = tomllib.loads((owner / "backup.toml").read_text(encoding="utf-8")).get("backup", {})
        ok = cfg.get("enabled") is False and {"destination", "source", "mirror", "exclude"} <= set(cfg)
    except (OSError, tomllib.TOMLDecodeError):
        ok = False
    check(ok, "owner examples: data_mock/owner/backup.toml parses, has every key, and is disabled")
    ctx = (owner / "context.md").read_text(encoding="utf-8") if (owner / "context.md").exists() else ""
    heads = ["## Purpose and tracking", "## Current state", "## Next step", "## My export", "## My setup",
             "## My decisions"]
    check(all(h in ctx for h in heads) and "invented" in ctx,
          "owner examples: data_mock/owner/context.md has every section and says it is invented")


def run_all(export: Path, derived: Path, *args: str, **extra: str) -> subprocess.CompletedProcess:
    """src/pipeline/run.py on a mock export (LINKEDIN_EXPORT set, so nothing is unzipped)."""
    env = dict(os.environ, LINKEDIN_EXPORT=str(export), LINKEDIN_DERIVED=str(derived),
               MPLCONFIGDIR=str(derived.parent / "mpl"), **extra)
    return subprocess.run([PY, "-I", "-B", str(REPO / "src/pipeline/run.py"), *args],
                          env=env, capture_output=True, text=True)


def check_run(export: Path, tmp: Path, names: list[str]) -> None:
    """The one-command run: start page, failures, and the steps after them."""
    d = tmp / "runall-out"
    r = run_all(export, d)
    index = d / "index.md"
    check(r.returncode == 0 and "7 of 7 steps done" in r.stdout,
          "run: every step done" + ("" if r.returncode == 0 else f" (got {r.returncode}: {r.stdout[-300:]})"))
    text = index.read_text(encoding="utf-8") if index.exists() else ""
    links = re.findall(r"\]\(([^)]+)\)", text)
    check(links and all((d / ln).exists() for ln in links), "run: every link on the start page leads to a file")
    check(all(f"[{rel}]" in text for rel in ["eda/report.md", "analysis/inbox.md", "analysis/ties.md",
                                             "analysis/job_search.md", "pseudo/leak_report.md"]),
          "run: the start page lists every report")
    check("- People in the code table:" in text and "expect 0): 0 columns" in text,
          "run: the start page carries the leak report's counts")
    check("LINKEDIN_EXPORT or LINKEDIN_DERIVED points elsewhere" in text,
          "run: no backup when the export or output folder is overridden")
    leak = (d / "pseudo/leak_report.md").read_text(encoding="utf-8").splitlines()
    head = next(ln for ln in leak if ln.startswith("| File |"))
    col = [c.strip() for c in head.strip("|").split("|")].index("Capitalized name-like token left")
    per_file: dict[str, int] = {}
    for ln in leak:
        cells = [c.strip() for c in ln.strip("|").split("|")]
        if ln.startswith("|") and len(cells) > col and cells[col].isdigit():
            per_file[cells[0]] = per_file.get(cells[0], 0) + int(cells[col])
    per_file = {f: n for f, n in per_file.items() if n}
    shown = sorted(per_file.items(), key=lambda kv: (-kv[1], kv[0]))[:3]   # run.py's LEAK_FILES_SHOWN
    m = re.search(r"Texts that still hold a capitalized word from someone's name: (\d+) \((.*?)\)", text)
    check(bool(m) and int(m.group(1)) == sum(per_file.values()) > 0
          and all(f"`{f}` {n}" in m.group(2) for f, n in shown) and "by column in the leak report" in m.group(2)
          and "shows messages only" in text and "read the flagged column in their copy in `pseudo/`" in text,
          "run: the start page gives the leak report's name-like total, every file it shows with its count, "
          "and how to review messages and other files")
    check("share any report" not in text and "never commit or publish" in text,
          "run: the start page agrees with the reports (they are never shared)")
    no_names(text, names, "run start page")

    df = tmp / "runfail-out"
    r = run_all(export, df, LINKEDIN_TEST_FAIL_STEP="analysis/ties")
    text = (df / "index.md").read_text(encoding="utf-8")
    check(r.returncode == 1 and "| Ties: strong, dormant and active contacts | failed |" in text
          and "| Job search: searches, saved jobs, who you know there | done |" in text,
          "run: a failing analysis is reported and the steps after it still run")
    dp = tmp / "runstop-out"
    r = run_all(export, dp, LINKEDIN_TEST_FAIL_STEP="pipeline/pseudonymize")
    text = (dp / "index.md").read_text(encoding="utf-8")
    check(r.returncode == 1 and text.count("| not run |") == 6 and not (dp / "eda").exists(),
          "run: when pseudonymizing fails, nothing else runs")


def section(text: str, title: str) -> str:
    """The body of a '## ' or '### ' section, up to the next heading of any level."""
    m = re.search(rf"^#+ {re.escape(title)}.*?$(.*?)(?=^#|\Z)", text, re.M | re.S)
    return m.group(1) if m else ""


def check_reports(export: Path, d: Path) -> None:
    """What the reports say on the full mock: issues a first reading turned up."""
    with (d / "pseudo/messages.csv").open(encoding="utf-8") as f:
        msgs = list(csv.DictReader(f))
    check(not any("[NAME]" in r["TO"].split(";") for r in msgs),
          "full: every message recipient with a profile URL gets a code, www. URLs and shared names too")
    eda = (d / "eda/report.md").read_text(encoding="utf-8")
    check("| [NAME] |" not in section(eda, "Most frequent counterparts"),
          "full: [NAME] (no name or URL) is not listed as a counterpart in the overview")
    with (export / "Jobs/Job Applications.csv").open(encoding="utf-8-sig") as f:
        applied = {r["Company Name"].strip() for r in csv.DictReader(f)}
    js = (d / "analysis/job_search.md").read_text(encoding="utf-8")
    untouched = section(js, "Companies where I know many people but")
    check(applied and untouched and not any(f"| {c} |" in untouched for c in applied),
          "full: a company applied to is not listed among companies with no saved job")
    check(not re.search(r"Searches for a person.*: 0%", js),
          "full: a search for a name that was removed counts as a person search")
    people_file = (d / "private/people.md").read_text(encoding="utf-8")
    check("\n-  - " not in people_file and "likely a closed account" in people_file,
          "full: connections with no name or URL are labelled in the private people file")
    recruiter = {r["FROM"] for r in msgs if r["CONVERSATION ID"] == "mock-recruiter"}
    ties = (d / "analysis/ties.md").read_text(encoding="utf-8")
    check(recruiter and not any(f"| {c} |" in ties for c in recruiter),
          "full: one unanswered message from a non-connection is mass mail, not a tie")
    check(re.search(r"## Dormant strong ties \([1-9]", ties) and re.search(r"strong ties: [1-9]\d*, of which "
          r"dormant: [1-9]\d* and active: [1-9]", ties),
          "full: the mock has dormant and active strong ties, so the ties report shows them")


def table_column(md: str, i: int = 0) -> set[str]:
    """Column i of the markdown table rows in md, each cell stripped (header and rule left out)."""
    rows = [ln for ln in md.splitlines() if ln.startswith("|") and not set(ln) <= set("|-: ")]
    return {ln.strip("|").split("|")[i].strip() for ln in rows[1:]}


def connection_rows(export: Path) -> tuple[list[list[str]], int]:
    """Connections.csv rows and the index of its header (a Notes preamble comes first)."""
    rows = read_rows(export / "Connections.csv")
    return rows, next(i for i, r in enumerate(rows) if "Company" in r and "URL" in r)


def check_nameless(export: Path, names: list[str]) -> None:
    """A recipient the export can't identify (no URL, a shared name) is [NAME], never a counterpart."""
    rows, hi = connection_rows(export)
    h = rows[hi]
    full = [f"{r[h.index('First Name')]} {r[h.index('Last Name')]}" for r in rows[hi + 1:]]
    shared = next((n for n in full if n.strip() and full.count(n) > 1), "")
    check(bool(shared), "nameless: the mock has two connections with the same name")
    with (export / "Profile.csv").open(encoding="utf-8-sig") as f:
        prof = next(csv.DictReader(f))
    owner = f"{prof['First Name']} {prof['Last Name']}"
    ex = copy_export(export, "nameless")
    m = read_rows(ex / "messages.csv")
    mh = m[0]
    extra = []
    for k in range(5):   # more messages than anyone else gets, so it would top the table
        r = [""] * len(mh)
        r[mh.index("CONVERSATION ID")] = "mock-nameless"
        r[mh.index("FROM")] = owner
        r[mh.index("TO")] = shared
        r[mh.index("DATE")] = f"2027-01-0{k + 1} 10:00:00 UTC"
        r[mh.index("CONTENT")] = f"Mock note {k}."
        r[mh.index("FOLDER")] = "INBOX"
        extra.append(r)
    write_rows(ex / "messages.csv", m + extra * 5)
    d = ex.parent.parent / "nameless-out"
    run(ex, d, "nameless")
    no_names(readable(d), names, "nameless")
    with (d / "pseudo/messages.csv").open(encoding="utf-8") as f:
        tos = [r["TO"] for r in csv.DictReader(f) if r["CONVERSATION ID"] == "mock-nameless"]
    eda = (d / "eda/report.md").read_text(encoding="utf-8")
    top = section(eda, "Most frequent counterparts")
    check(tos and all(t == "[NAME]" for t in tos) and "| P0" in top and "| [NAME] |" not in top
          and "Left out: 25 messages with someone the export doesn't identify" in top,
          "nameless: [NAME] is left out of the overview's counterparts, and the report says how many")


def check_targets(export: Path, names: list[str]) -> None:
    """Target and untouched companies: an application-only company, a search-only company, and a
    saved company whose name has a trailing space in Connections."""
    rows, hi = connection_rows(export)
    ci = rows[hi].index("Company")
    queries = (export / "SearchQueries.csv").read_text(encoding="utf-8").lower()
    by_size = sorted({r[ci] for r in rows[hi + 1:] if r[ci].strip() and r[ci].lower() not in queries},
                     key=lambda c: (-sum(r[ci] == c for r in rows[hi + 1:]), c))   # deterministic
    saved_co, applied_co, searched_co, other_co = by_size[:4]
    ex = copy_export(export, "targets")
    first = next(i for i in range(hi + 1, len(rows)) if rows[i][ci] == saved_co)
    rows[first][ci] = saved_co + " "
    write_rows(ex / "Connections.csv", rows)
    for f in ex.glob("Jobs/Saved Jobs*.csv"):
        sj = read_rows(f)
        k = sj[0].index("Company Name")
        write_rows(f, [sj[0]] + [r[:k] + [saved_co] + r[k + 1:] for r in sj[1:] if r])
    ap = read_rows(ex / "Jobs/Job Applications.csv")
    k = ap[0].index("Company Name")
    write_rows(ex / "Jobs/Job Applications.csv", [ap[0]] + [r[:k] + [applied_co] + r[k + 1:] for r in ap[1:] if r])
    q = (ex / "SearchQueries.csv").read_text(encoding="utf-8")
    (ex / "SearchQueries.csv").write_text(q + f"2027/01/10 21:00:00 UTC,{searched_co.lower()}\n", encoding="utf-8")
    d = ex.parent.parent / "targets-out"
    run(ex, d, "targets")
    no_names(readable(d), names, "targets")
    js = (d / "analysis/job_search.md").read_text(encoding="utf-8")
    untouched = section(js, "Companies where I know many people but")
    check(f"| {applied_co} | 0 | 1 |" in js, "targets: a company with an application and no saved job is a target")
    listed = table_column(untouched)   # stripped cells, so a padded label still counts as listed
    ok = not {saved_co, applied_co, searched_co} & listed and other_co in listed
    check(ok, "targets: companies saved (also with a trailing space), applied to or searched for are not untouched"
          + ("" if ok else f" (saved {saved_co}, applied {applied_co}, searched {searched_co}, other {other_co}; "
                           f"got {sorted(listed)})"))


def check_undated_jobs(export: Path, names: list[str]) -> None:
    """Saved jobs without dates, and applications without a company: job search still runs."""
    for label, apps in (("jobs-nodate", "drop"), ("jobs-nocompany", "no company")):
        ex = copy_export(export, label)
        for f in ex.glob("Jobs/Saved Jobs*.csv"):
            sj = read_rows(f)
            k = sj[0].index("Saved Date")
            write_rows(f, [sj[0]] + [r[:k] + [""] + r[k + 1:] for r in sj[1:] if r])
        a = ex / "Jobs/Job Applications.csv"
        if apps == "drop":
            a.unlink()
        else:
            ap = read_rows(a)
            k = ap[0].index("Company Name")
            write_rows(a, [r[:k] + r[k + 1:] for r in ap if r])
        d = ex.parent.parent / f"{label}-out"
        run(ex, d, label)
        js = (d / "analysis/job_search.md").read_text(encoding="utf-8") if (d / "analysis/job_search.md").exists() else ""
        want = ("no saved job or application has a date" if apps == "drop"
                else "No saved job or application from")
        check(want in js, f"{label}: job search says why there are no target companies")


def check_placeholder_companies(export: Path, names: list[str]) -> None:
    """Every connection company blank or a placeholder employer: job search still finishes."""
    ex = copy_export(export, "placeholders")
    rows, hi = connection_rows(ex)
    ci = rows[hi].index("Company")
    for k, r in enumerate(rows[hi + 1:]):
        r[ci] = ("Stealth", "", "Self-employed", "Freelance")[k % 4]
    write_rows(ex / "Connections.csv", rows)
    d = ex.parent.parent / "placeholders-out"
    run(ex, d, "placeholders")
    js = (d / "analysis/job_search.md").read_text(encoding="utf-8") if (d / "analysis/job_search.md").exists() else ""
    untouched = section(js, "Companies where I know many people but")
    check("- None." in untouched and not table_column(untouched),
          "placeholders: with only placeholder employers, job search finishes with an empty untouched list")


def unmarked(mock_zip: Path, out: Path) -> Path:
    """A copy of a mock zip without its marker: shaped like a real export, for the unzip checks."""
    out.mkdir(parents=True)
    dest = out / mock_zip.name
    with zipfile.ZipFile(mock_zip) as src, zipfile.ZipFile(dest, "w") as z:
        for n in src.namelist():
            if n != "MOCK_EXPORT.txt":
                z.writestr(n, src.read(n))
    return dest


def check_guard(mock_zip: Path, tmp: Path) -> None:
    """A mock zip is refused in the real drop folder, a real one in the mock folder."""
    sys.path.insert(0, str(REPO / "src/pipeline"))
    import run as RUN  # noqa: E402

    check(RUN.is_mock_zip(mock_zip), "guard: the mock zip carries its marker")
    real = tmp / "guard-real"
    real.mkdir()
    (real / mock_zip.name).write_bytes(mock_zip.read_bytes())
    try:
        RUN.prepare_export(real)
        raised = False
    except RUN.WrongFolder:
        raised = True
    check(raised and not list(real.glob("export_*")), "guard: a mock zip in the real drop folder stops the run, nothing unzipped")

    fake = unmarked(mock_zip, tmp / "guard-mock")
    try:
        RUN.prepare_mock(fake.parent, tmp / "guard-mock-out")
        raised = False
    except RUN.WrongFolder:
        raised = True
    check(raised and not list(fake.parent.glob("export_*")),
          "guard: a zip without the marker in the mock folder stops the run, nothing unzipped")

    mock = tmp / "guard-mock-ok"
    mock.mkdir()
    (mock / mock_zip.name).write_bytes(mock_zip.read_bytes())
    out = tmp / "guard-mock-ok-out"
    (out / "stale").mkdir(parents=True)
    (mock / "export_2000-01-01").mkdir()
    export = RUN.prepare_mock(mock, out)
    check((export / "Connections.csv").exists() and not out.exists() and not (mock / "export_2000-01-01").exists(),
          "mock: each run unzips afresh and clears the earlier output")


def check_mock_run(tmp: Path) -> None:
    """The shipped zip is what make_mock_zip.py builds now, and ./run.sh --mock runs on it."""
    shipped = list((REPO / "data_mock/raw").glob("*.zip"))
    fresh = tmp / "fresh-zip"
    r = subprocess.run([PY, "-I", "-B", str(REPO / "src/mock_utils/make_mock_zip.py"), "--out", str(fresh)],
                       capture_output=True, text=True)
    made = list(fresh.glob("*.zip"))
    check(r.returncode == 0 and len(shipped) == 1 and len(made) == 1
          and shipped[0].name == made[0].name and shipped[0].read_bytes() == made[0].read_bytes(),
          "mock zip: data_mock/raw/ holds one zip, the same as a fresh build (rerun src/mock_utils/make_mock_zip.py)")
    if not shipped:
        return
    real_index = REPO / "data/derived/index.md"
    before = real_index.stat().st_mtime if real_index.exists() else None
    r = subprocess.run([PY, "-I", "-B", str(REPO / "src/pipeline/run.py"), "--mock"], capture_output=True, text=True,
                       env=dict(os.environ, MPLCONFIGDIR=str(tmp / "mock-mpl")))
    d = REPO / "data_mock/derived"
    text = (d / "index.md").read_text(encoding="utf-8") if (d / "index.md").exists() else ""
    check(r.returncode == 0 and "7 of 7 steps done" in r.stdout and text.startswith("# Mock LinkedIn data")
          and "Skipped: a mock run" in text,
          "mock run: --mock runs every step into data_mock/derived/, no backup"
          + ("" if r.returncode == 0 else f" (got {r.returncode}: {r.stdout[-300:]})"))
    check((real_index.stat().st_mtime if real_index.exists() else None) == before,
          "mock run: data/derived/ untouched")
    m = tmp / "mock-names"
    subprocess.run([PY, "-I", str(REPO / "src/mock_utils/mock_export.py"), "--out", str(m)],
                   check=True, capture_output=True, text=True)
    names = [n for n in (m / "names_to_hide.txt").read_text(encoding="utf-8").splitlines() if n]
    no_names(readable(d) + text, names, "mock run")


def check_unzip(mock_zip: Path, tmp: Path) -> None:
    """run.py's unzip step, on a temporary drop folder (never data/)."""
    sys.path.insert(0, str(REPO / "src/pipeline"))
    import run as RUN  # noqa: E402

    mock_zip = unmarked(mock_zip, tmp / "unmarked")   # a real export has no marker
    drop = tmp / "drop"
    drop.mkdir()
    complete = drop / mock_zip.name
    complete.write_bytes(mock_zip.read_bytes())
    with zipfile.ZipFile(drop / "Basic_LinkedInDataExport_01-20-2027.zip", "w") as z:
        z.writestr("Profile.csv", "First Name,Last Name\nMock,Basic\n")
    notes = RUN.prepare_export(drop)
    export = drop / "export_2027-01-15"
    check((export / "Connections.csv").exists() and (export / RUN.MARKER).read_text().strip() == complete.name
          and not (drop / "export_2027-01-20").exists(),
          "unzip: the Complete archive wins over a newer Basic one")
    check(complete.read_bytes() == mock_zip.read_bytes() and not list(drop.glob(".partial_*")),
          "unzip: the zip is left as is and no partial folder remains")
    check(any("already unzipped" in n for n in RUN.prepare_export(drop)) and notes,
          "unzip: a second run does not unzip again")

    basic = tmp / "drop-basic"
    basic.mkdir()
    (drop / "Basic_LinkedInDataExport_01-20-2027.zip").rename(basic / "Basic_LinkedInDataExport_01-20-2027.zip")
    check(any("Basic archive" in n for n in RUN.prepare_export(basic)), "unzip: a Basic archive alone gets a note")

    nested = tmp / "drop-nested"
    nested.mkdir()
    with zipfile.ZipFile(mock_zip) as src, zipfile.ZipFile(nested / mock_zip.name, "w") as z:
        for n in src.namelist():
            z.writestr(f"Complete_LinkedInDataExport/{n}", src.read(n))
    RUN.prepare_export(nested)
    check((nested / "export_2027-01-15/Connections.csv").exists(), "unzip: one top folder in the zip is flattened")

    browser = tmp / "drop-browser"
    unzipped = browser / mock_zip.stem
    unzipped.mkdir(parents=True)
    with zipfile.ZipFile(mock_zip) as z:
        z.extractall(unzipped)
    RUN.prepare_export(browser)
    check((browser / "export_2027-01-15/Connections.csv").exists() and not unzipped.exists(),
          "unzip: a folder the browser unzipped is used")

    for label, entry in [("parent path", "../escaped.csv"), ("absolute path", "/escaped.csv")]:
        bad = tmp / f"drop-bad-{label.split()[0]}"
        bad.mkdir()
        with zipfile.ZipFile(bad / mock_zip.name, "w") as z:
            z.writestr("Profile.csv", "First Name\nMock\n")
            z.writestr(entry, "x\n")
        try:
            RUN.prepare_export(bad)
            raised = False
        except RUN.Unsafe:
            raised = True
        check(raised and not (tmp / "escaped.csv").exists() and not list(bad.glob("export_*")),
              f"unzip: a zip entry with a {label} stops the run and nothing is written")


def main() -> int:
    schema_before = SCHEMA.read_bytes()
    check_owner_examples()
    with tempfile.TemporaryDirectory() as t:
        tmp = Path(t)

        # full export: names, account files, unnamed senders, private files
        export, names = make_export(tmp, "full")
        check_run(export, tmp, names)
        check_unzip(next((tmp / "full-mock").glob("*.zip")), tmp)
        check_guard(next((tmp / "full-mock").glob("*.zip")), tmp)
        check_mock_run(tmp)
        d = tmp / "full-out"
        run(export, d, "full")
        no_names(readable(d), names, "full")
        check_app(d, names, "full", names_shown=True,
                  says=("Made before the 2026-12-20 cutoff", "No email, phone or full name left"))
        check_model(d)
        check(not (d / "pseudo/Logins.csv").exists(), "full: account file not copied to pseudo")
        check("(account file, not counted)" in (d / "data_model_stats.md").read_text(), "full: account file not counted")
        msgs = (d / "pseudo/messages.csv").read_text(encoding="utf-8")
        check(len(set(re.findall(r"\bU[0-9a-f]{6}\b", msgs))) >= 2, "full: unnamed senders get per-conversation U-codes")
        check("LinkedIn Member" not in msgs, "full: no 'LinkedIn Member' left in messages")
        check((d / "private/people.md").exists(), "full: private people file written by the pipeline")
        check_reports(export, d)
        check_nameless(export, names)
        check_targets(export, names)
        check_undated_jobs(export, names)
        check_placeholder_companies(export, names)
        # the owner's first name in their own conversations
        with (export / "Profile.csv").open(encoding="utf-8-sig") as f:
            first = next(csv.DictReader(f))["First Name"]
        check(f"Thanks {first}!" not in msgs and first not in (d / "analysis/inbox.md").read_text(encoding="utf-8"),
              "full: the owner's first name is hidden in their own conversations and the inbox previews")

        # unknown file and a bare link
        extra = copy_export(export, "variant")
        # a known name as an unknown file's header, uncommon link endings
        # an all-caps ending, a phone right after a date
        (extra / "Additional.csv").write_text(
            f"Label,Value,{names[0]}\nKnown person,{names[0]},x\nLink,see example.org/page,x\n"
            "Rare link,see example.museum/page,x\nCaps link,see EXAMPLE.MUSEUM/page,x\n"
            "Date and phone,2027-01-15 415-555-0102,x\nNot links,Node.js/React and B.Sc/M.Sc,x\n", encoding="utf-8")
        # a known name in a column that is not free text
        # a known name as an extra header of a known file
        rows = read_rows(extra / "Connections.csv")
        hi = next(i for i, r in enumerate(rows) if "Company" in r)
        rows[hi + 1][rows[hi].index("Company")] = f"{names[0]} Consulting"
        # the owner's first name alone in a column that is not free text
        rows[hi + 2][rows[hi].index("Company")] = f"{first} Labs"
        rows = rows[:hi] + [rows[hi] + [names[1]]] + [r + [""] for r in rows[hi + 1:]]
        write_rows(extra / "Connections.csv", rows)
        # an email in an extra message column
        rows = read_rows(extra / "messages.csv")
        write_rows(extra / "messages.csv", [rows[0] + ["EXTRA"]] + [r + [f"mock-extra@example.test Thanks {first}!"]
                                                                    for r in rows[1:]])
        # an account file whose first line is one field and second a data row
        (extra / "Registration.csv").write_text(f"Label\n{names[0]},x\n", encoding="utf-8")
        # an account file whose first line is a multi-field data row
        (extra / "Logins.csv").write_text(f"{names[0]},mock-account@example.test\n", encoding="utf-8")
        dv = tmp / "variant-out"
        run(extra, dv, "variant")
        no_names(readable(dv), names, "variant")
        add = (dv / "pseudo/Additional.csv").read_text(encoding="utf-8")
        report = (dv / "pseudo/leak_report.md").read_text(encoding="utf-8")
        model = (dv / "data_model.md").read_text(encoding="utf-8") + (dv / "data_model_stats.md").read_text(encoding="utf-8")
        check(names[0] not in add.splitlines()[0] and names[0] not in report,
              "variant: a known name as an unknown file's header is hidden (CSV and leak report)")
        check(names[0] not in add, "variant: a known name in an unknown file is hidden")
        conn_out = (dv / "pseudo/Connections.csv").read_text(encoding="utf-8")
        check(names[0] not in conn_out, "variant: a known name in a company cell is hidden")
        check(names[1] not in conn_out and names[1] not in model and names[1] not in report,
              "variant: a known name as a known file's header is hidden (CSV, data model, stats, report)")
        check(all(x not in add for x in ["example.org/page", "example.museum/page", "EXAMPLE.MUSEUM/page"])
              and "[URL]" in add, "variant: links without a scheme are replaced, any domain ending, either case")
        check("415-555-0102" not in add and "2027-01-15 [PHONE]" in add, "variant: a phone right after a date is replaced, the date kept")
        check("Node.js/React and B.Sc/M.Sc" in add, "variant: 'Node.js/React' and 'B.Sc/M.Sc' are not links")
        vmsgs = (dv / "pseudo/messages.csv").read_text(encoding="utf-8")
        check("mock-extra@example.test" not in vmsgs, "variant: an email in an extra message column is replaced")
        check(f"{first} Labs" not in conn_out and "ME Labs" in conn_out
              and f"Thanks {first}!" not in vmsgs and "Thanks ME!" in vmsgs,
              "variant: the owner's first name alone is hidden in a company cell and an extra message column")
        check("Full names left in headers or other columns (every header and column is checked; expect 0): 0 columns" in report,
              "variant: leak report checks every column for full names")
        check(names[0] not in model and "mock-account@example.test" not in model,
              "variant: malformed account files show no data row in the data model")
        check("`Additional.csv`" in report, "variant: unknown file listed in the leak report")
        check("- new file `Additional.csv`" in (dv / "data_model.md").read_text(encoding="utf-8"),
              "variant: a file not in the committed schema is listed as new in the data model")

        # connections without dates
        nodates = copy_export(export, "nodates")
        (nodates / "Connections.csv").write_text(
            "First Name,Last Name,URL\nMock,Person,https://www.linkedin.com/in/mock-person\n", encoding="utf-8")
        # searches without dates
        (nodates / "SearchQueries.csv").write_text("Search Query\nmock analyst\nmock analyst\nmock engineer\n",
                                                   encoding="utf-8")
        dd = tmp / "nodates-out"
        run(nodates, dd, "no dates")
        check("no connection dates in this export" in (dd / "eda/report.md").read_text(encoding="utf-8"),
              "no dates: the EDA report says the per-year chart is skipped")
        js = (dd / "analysis/job_search.md").read_text(encoding="utf-8")
        check("no search dates in this export" in js and "| mock analyst | 2 |" in js,
              "no dates: job search skips searches per month and keeps the query counts")

        # a message file without its conversation id column
        nocid = copy_export(export, "nocid")
        m = nocid / "messages.csv"
        rows = read_rows(m)
        drop = rows[0].index("CONVERSATION ID")
        write_rows(m, [r[:drop] + r[drop + 1:] for r in rows])
        dn = tmp / "nocid-out"
        run(nocid, dn, "no conversation id")
        check(not (dn / "pseudo/messages.csv").exists()
              and "`messages.csv`: no CONVERSATION ID" in (dn / "pseudo/leak_report.md").read_text(encoding="utf-8"),
              "no conversation id: messages skipped, not copied, and the leak report says so")
        no_names(readable(dn), names, "no conversation id")
        check_app(dn, names, "no conversation id", names_shown=False)

        # a rerun after a file left the export keeps no stale copy
        gone = copy_export(export, "gone")
        dg = tmp / "gone-out"
        run(gone, dg, "rerun")
        had = (dg / "pseudo/Shares.csv").exists()
        (gone / "Shares.csv").unlink()
        run(gone, dg, "rerun without Shares")
        check(had and not (dg / "pseudo/Shares.csv").exists()
              and "- `Shares.csv`" in (dg / "pseudo/leak_report.md").read_text(encoding="utf-8"),
              "rerun: a file gone from the export leaves the pseudo folder, and the leak report lists it")

        # post-cutoff export: no company, title or email
        export, names = make_export(tmp, "post", "--post-cutoff")
        dp = tmp / "post-out"
        run(export, dp, "post-cutoff")
        no_names(readable(dp), names, "post-cutoff")
        check_app(dp, names, "post-cutoff", names_shown=True,
                  says=("After the 2026-12-20 cutoff", "Skipped: companies, roles and seniority",
                        "Skipped: matching companies to connections"))
        js = (dp / "analysis/job_search.md").read_text(encoding="utf-8")
        check("coverage is unknown" in js and "with no connection at all" not in js,
              "post-cutoff: job search says company coverage is unknown")
        check(not (dp / "private/people.md").exists(), "post-cutoff: people file skipped")
        run_all(export, tmp / "post-runall-out")
        idx = (tmp / "post-runall-out/index.md").read_text(encoding="utf-8")
        check("private/people.md" not in idx and "private/code_table.csv" in idx
              and "no company or title" in idx,
              "post-cutoff: the start page lists only the private files made, and says company is missing")
        # EDA says it skips the jobs-to-connections match
        check("Skipped: connections at companies I saved a job at" in (dp / "eda/report.md").read_text(encoding="utf-8"),
              "post-cutoff: EDA says the connections-at-saved-companies match is skipped")
        # a post-cutoff export rerun into a folder made from a full one
        run(export, d, "post-cutoff into the full output")
        check(not (d / "private/people.md").exists(), "post-cutoff rerun: the earlier people file is removed")

        # sparse export: header-only messages and posts
        export, names = make_export(tmp, "sparse", "--sparse")
        ds = tmp / "sparse-out"
        run(export, ds, "sparse")
        no_names(readable(ds), names, "sparse")
        check_app(ds, names, "sparse", names_shown=False, says=("Skipped: the inbox",))

    check(SCHEMA.read_bytes() == schema_before, "repo: committed reference/linkedin_data_model.md untouched")

    # the app stays local, and its test harness never renders the real output
    cfg = tomllib.loads((REPO / ".streamlit/config.toml").read_text(encoding="utf-8"))
    check(cfg.get("server", {}).get("address") == "127.0.0.1"
          and cfg.get("browser", {}).get("gatherUsageStats") is False,
          "app: .streamlit/config.toml serves on 127.0.0.1 only, usage statistics off")
    r = subprocess.run([PY, "-I", str(REPO / "src/mock_utils/app_probe.py")], capture_output=True, text=True,
                       env=dict(os.environ, LINKEDIN_DERIVED=str(REPO / "data/derived")))
    check(r.returncode == 2 and not r.stdout, "app: the test harness refuses the real output folder")

    # loading the analysis scripts never looks up the raw export
    probe = ("import runpy, sys, glob\n"
             f"sys.path.insert(0, {str(REPO / 'src/lib')!r})\n"
             "import common\n"
             f"for f in sorted(glob.glob({str(REPO / 'src/analysis/*.py')!r})):\n"
             "    runpy.run_path(f, run_name='probe')\n"
             "print(common._raw_cache is None)\n")
    r = subprocess.run([PY, "-I", "-c", probe], capture_output=True, text=True,
                       env=dict(os.environ, MPLBACKEND="Agg"))
    check(r.stdout.strip().endswith("True"), "repo: loading the analysis scripts does not look up the raw export"
          + ("" if r.returncode == 0 else f" (got {r.returncode}: {r.stderr.strip()[-200:]})"))
    for ok, what in results:
        print(("PASS " if ok else "FAIL ") + what)
    failed = sum(not ok for ok, _ in results)
    print(f"\n{len(results) - failed} passed, {failed} failed")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
