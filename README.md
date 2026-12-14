# LinkedIn Data Exploration

See what's in your LinkedIn data archive: your network, activity, messages
and job search, on your own machine. Works for any account.

**Status:** working tool.

**Your data stays with you:**

- **Plain scripts, no AI.** Everything the tool does is ordinary,
  deterministic Python (pandas, matplotlib, Streamlit). No AI model runs
  as part of it, and the same export always gives the same reports.
  Every name, number and date comes from your archive. The tool adds
  only fixed rules (seniority keywords, a public Hebrew word list,
  LinkedIn's file format) and thresholds you can change.
- **Nothing leaves your machine.** The tool makes no network calls and
  sends nothing to any outside service; the app is served on your own
  computer only, with usage statistics off. The only download is the
  Python packages at first setup.
- **Not in git, not in a backup unless you say so.** Your export and
  everything made from it live in `data/`, which is never under source
  control. Nothing is copied anywhere unless you set up a backup
  yourself, to a folder you choose and approve.
- **Safe to use with Claude Code.** People in your export are replaced by
  codes (P0042; you are ME) before anything is analyzed, and Claude works
  only on those coded copies. Committed rules, a guard hook and Claude
  Code's sandbox block it from reading the raw export or the real names.
  What Claude does read (coded copies and reports) goes to Anthropic, as
  with any Claude Code session.
- **Other AI coding assistants are not covered.** The guards are Claude
  Code settings; tools such as Codex, Cursor or Copilot don't read them,
  and may read and send `data/` as it is. Don't point them at this folder
  unless you set up equivalent protections for them.

![The app's overview tab on the invented mock account: key numbers, who to reply to, who to get back in touch with, where to ask for an intro](docs/images/app/01_overview_names_off.png)

*The app on the invented mock account that ships with the repo. Every
name, company and number in these screenshots is made up.*

## Try it first, on invented data

The repo ships a mock export: a zip shaped like LinkedIn's, in
`data_mock/raw/`, where every name, company and message is invented.
Run `./run.sh --mock`, then open `data_mock/derived/index.md` to see
every report and chart this tool makes. A mock run never touches
`data/`, and the two folders never mix: the run stops if the mock zip is
put in `data/raw/`, or a real export in `data_mock/raw/`.

## Quick start

1. **Request your data from LinkedIn.** Me > Settings & Privacy > Data
   privacy > Download your data > choose the larger archive (all
   categories) > Request archive. LinkedIn emails you when it's ready,
   usually within a day; the download link expires after 72 hours.
   LinkedIn may send a smaller "Basic" archive first: wait for the
   "Complete" one.
   Exports made before 2026-12-20 include your connections' company,
   title and email; exports from that date on don't, so keep an older
   one if you have it.
2. **Put the zip in `data/raw/`** in this folder, as downloaded. No need to
   unzip it (if your browser already did, put the folder there instead).
3. **Run `./run.sh`** in a terminal, in this folder. The first run sets up
   Python by itself (needs Python 3.11 or newer); after that a run takes a
   minute or two.
4. **Open `data/derived/index.md`.** It links every report and chart, says
   what was skipped for missing data, and what to check.

### What you get

To see it on invented data first, run `./run.sh --mock` (above).

- **Overview** (`eda/report.md`): who is in your network (company, role,
  seniority), how it grew, your posts, comments and reactions, messages,
  invitations, endorsements, saved jobs. With charts.
- **Inbox** (`analysis/inbox.md`): conversations waiting on you, unanswered
  messages (personal vs mass mail), how fast you reply.
- **Ties** (`analysis/ties.md`): close contacts you've gone quiet with, who
  you talk to now, how many of each year's connections you ever messaged.
- **Job search** (`analysis/job_search.md`): your searches, saved jobs vs
  applications, and who you know at the companies.
- **Data model** (`data_model.md`): which files and columns your export has.

Reports show people as codes (P0042; you are ME). The real names stay in
`data/derived/private/`, for you only: who you know at your top companies,
and samples to check the name removal by eye.

### The app

`./run.sh --app-only` opens the same results as an interactive app in your
browser (`./run.sh --app` runs the pipeline first; add `--mock` for the
invented account). It opens at http://localhost:8501 in your default
browser once the app is up (`--no-browser` skips that). The first tab is an overview: key numbers, who to reply
to, who to get back in touch with, where to ask for an intro, and a
timeline. The other tabs go by purpose:

- **Network**: growth, companies, seniority, title words; filter by year,
  company and seniority.
- **Relationships**: dormant and active ties, who starts conversations,
  how many of each year's connections you ever messaged, endorsements owed.
- **Inbox**: waiting on you, unanswered, reply rates and times, a
  conversation reader.
- **Job search**: target companies and who you know there, saved jobs vs
  applications, searches.
- **Presence**: posting cadence, skills you list vs skills others endorse,
  what LinkedIn infers about you and what you follow.
- **Data & privacy**: before or after the cutoff, which files you have,
  fill rates, and how well names were removed.

Thresholds (what counts as recent, a strong tie, dormant, active) are
sliders in the sidebar.

![The Network tab: new connections per year, top companies and seniority](docs/images/app/03_network_growth_companies.png)

![The Job search tab: target companies and who you know there, by code](docs/images/app/07_jobs_who_i_know.png)

It runs on your machine only (127.0.0.1, usage statistics off) and is
never deployed. People are codes; the sidebar's **Show real names** reads
your private code table while it's on, for you alone, and is off again
on every restart.

![The overview with Show real names on: the same view as at the top of this page, with names instead of codes and a warning in the sidebar](docs/images/app/02_overview_names_on.png)

*The same view with **Show real names** on (compare the screenshot at
the top): codes become names, here invented ones, and the sidebar warns
not to share the page.*

### Before you share anything

Check the name removal: the start page shows the counts from the leak
report, then points you to `data/derived/private/review_sample.md` (50
messages before and after) and `replaced_words.csv`. Read them yourself.

![The Data & privacy tab: how well names were removed, with no email, phone or full name left in the checked columns](docs/images/app/09_privacy_name_removal.png)

### Back up your export

Your zip is the only copy, and an export made before 2026-12-20 can't be
downloaded again with company and title. Set up a backup once (see
[Backing up](#backing-up)); after that, every `./run.sh` syncs it.

## Working with Claude Code

The repo is set up for [Claude Code](https://claude.com/claude-code): ask it
questions about your data and it reads only the pseudonymized copies and
the reports, never the raw export or real names. This is enforced, not just
asked (see [Privacy](#privacy)). When a question needs a name,
`src/pipeline/reveal.py <code>` shows one, and asks you each time.

Optional: tell Claude your context once. Copy the mock owner's
`data_mock/owner/context.md` to `data/owner/context.md` and replace every
answer with yours, or ask Claude to do it with you: why you exported your data, where the work
stands, your setup and decisions. `CLAUDE.md` imports it into every
session, so each one picks up where the last stopped. It stays in `data/`
(never committed, backed up) and holds no data: it is sent with every
session.

## What's here

```
src/
  lib/          shared code, no outputs of its own
  pipeline/     prepares the data: pseudonymize, data model, reveal a code
  analysis/     reads the pseudonymized copies only; writes reports with codes only
  app/          the local Streamlit app over the same results
  mock_utils/   mock export generator, the shipped mock zip's builder, checks, app screenshots (invented data only)
docs/images/    README screenshots, taken on the mock account
reference/      outside facts the code relies on (see its README):
  linkedin_data_model.md   LinkedIn's archive format for any account: files, columns, join keys
  he_50k.txt               Hebrew word frequencies (public list, a fixed snapshot)
run.sh          the one command: sets up Python, runs src/pipeline/run.py
data/           yours, never in git (made by the run; covered by the backup)
  owner/        your context.md and backup.toml
  raw/          your export as downloaded
  derived/      pseudonymized copies, reports, your data model; private/ holds real names
data_mock/      an invented account, laid out like data/ (only owner/ and raw/ in git)
  owner/        the mock owner's context.md and backup.toml: the examples for yours
  raw/          the shipped mock zip; ./run.sh --mock runs on it
  derived/      what a mock run produces (not in git)
```

Nothing in git is about one account: everything personal stays in `data/`.
`data_mock/` mirrors it with invented values, so its files double as examples.

| Path | What it is |
|---|---|
| `src/lib/common.py` | Paths, finding the export, and a loader that copes with the export's quirks (preamble lines, unquoted commas, two profile URL formats) |
| `src/lib/hebrew.py` | Matches names written in Hebrew by consonant skeleton, so full and defective spellings match |
| `src/lib/pseudo.py` | Loads the pseudonymized copies; a missing file or column never fails |
| `src/lib/messages.py` | Conversation model: one row per conversation, reply gaps, ties per person |
| `src/lib/report.py` | Chart style and markdown table helpers |
| `src/lib/insights.py` | Every number the reports and the app show, computed once (thresholds at its top) |
| `src/app/app.py` | The app: sidebar, tabs; `bundle.py` loads the data, `names.py` is the only part that reads real names (toggle, off by default), `tabs/` one file per tab |
| `src/pipeline/run.py` | Everything in order: unzips the export, runs each step, backs up, writes the start page |
| `src/pipeline/pseudonymize.py` | Gives every person a stable code (P0042, me = ME) and removes names, emails, phones and links from free text, in English and Hebrew |
| `src/pipeline/schema.py` | Writes this export's data model (with inferred kinds) and local stats to `data/derived/`, ending with any file or column not yet in `reference/linkedin_data_model.md`, which is maintained by hand |
| `src/pipeline/people.py` | Writes the private people file: who I know at my top and target companies (real names) |
| `src/pipeline/backup.py` | Backs up `data/` to a folder you configured and approved |
| `src/pipeline/reveal.py` | Maps a code back to a name, locally |
| `src/analysis/eda.py` | Broad first exploration: network, activity, messages, invitations, endorsements, jobs |
| `src/analysis/inbox.py` | Conversations waiting on me, unanswered messages (personal vs mass mail), reply patterns |
| `src/analysis/ties.py` | Dormant strong ties, active ties, share of each year's connections ever messaged, activity per year |
| `src/analysis/job_search.py` | Searches, saved jobs vs applications, target companies and who I know there |
| `src/mock_utils/mock_export.py` | Makes a mock export (every value invented; `--post-cutoff`, `--sparse`) plus a list of its names, for tests |
| `src/mock_utils/make_mock_zip.py` | Builds the shipped mock zip in `data_mock/raw/` (the same bytes on every build) |
| `src/mock_utils/check_mock.py` | Runs the whole pipeline on mock exports and checks the privacy and robustness guarantees |
| `src/mock_utils/app_probe.py` | Renders the app headless on a mock output, names off and on, for the checks (refuses `data/derived/`) |
| `src/mock_utils/app_screenshots.py` | Retakes the README screenshots on the mock with headless Chrome; mock only, refuses while `data/` holds your files, and needs a one-off sandbox exception (steps in the script) |
| `data_mock/raw/` | The shipped mock export, for `./run.sh --mock` |

## Data layout (not in git)

```
data/
  raw/                       drop the zip here (the only folder in git, empty)
  raw/export_<YYYY-MM-DD>/   the unzipped export, made by run.sh
  derived/
    index.md                 start page: links, what was skipped, what to check
    pseudo/                  pseudonymized copies + leak report
    eda/                     broad report + charts
    analysis/                inbox.md, ties.md, job_search.md
    data_model.md            schema of this export (data_model_stats.md: rows, fill rates)
    private/                 real names: code table, people lists, review files
```

## Running it

`./run.sh` does all of this: it creates `.venv` and installs the
requirements when needed, unzips the export (the newest "Complete" zip in
`data/raw/` wins over a "Basic" one; unzipped once to
`data/raw/export_<YYYY-MM-DD>/`, the zip left as is), runs each step below,
syncs the backup if you approved one (`--no-backup` skips it), and writes
`data/derived/index.md`. If pseudonymizing fails, nothing else runs; if one
analysis fails, the others still do. Claude runs the same thing as
`.venv/bin/python -I src/pipeline/run.py`.

The steps, one by one:

```
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
.venv/bin/python -I src/pipeline/pseudonymize.py
.venv/bin/python -I src/pipeline/schema.py
.venv/bin/python -I src/pipeline/people.py
.venv/bin/python -I src/analysis/eda.py
.venv/bin/python -I src/analysis/inbox.py
.venv/bin/python -I src/analysis/ties.py
.venv/bin/python -I src/analysis/job_search.py
```

- **Checks:** `.venv/bin/python -I src/mock_utils/check_mock.py` runs all
  of this on mock exports and checks it; run it after changing `src/`.
  It also runs `./run.sh --mock` and fails when the shipped mock zip
  differs from what `src/mock_utils/make_mock_zip.py` builds now.
- **Export:** the newest `data/raw/export_*/` folder is used; set
  `LINKEDIN_EXPORT` to point elsewhere (nothing is unzipped then). Keep
  real exports in `data/raw/`: Claude's deny rules and sandbox cover that
  folder only, so the mock goes in `data_mock/` (`--mock`) and the
  override is for other mock exports.
- **Another account:** set `LINKEDIN_DERIVED` to a separate folder so its
  codes, reports and data model stay apart from the default ones.
- **Differences between exports:** missing files are skipped and noted in
  the reports; the cases covered by `check_mock.py` (post-cutoff, sparse,
  no conversation id, no connection dates, extra or unknown columns and
  files) run through. Other missing columns may still stop a script: that
  is a bug to report. Exports made after 2026-12-20 have no email,
  company or title for connections; the company sections say so.
- **Hebrew:** the repo ships `reference/he_50k.txt`, the
  [hermitdave/FrequencyWords](https://github.com/hermitdave/FrequencyWords)
  Hebrew 50k list (CC BY-SA 4.0), committed unmodified as a fixed
  snapshot; common words on it are never treated as names. Where it came
  from and how it is used: `reference/README.md`.

## Backing up

`data/` holds the only copy of an export that can't be downloaded again,
so back it up outside the repo:

1. `mkdir -p data/owner && cp data_mock/owner/backup.toml data/owner/` (gitignored) and set `enabled`
   and `destination` (`~` and one `*` above the last folder are expanded).
2. `.venv/bin/python -I src/pipeline/backup.py --check` shows the setup.
3. `.venv/bin/python -I src/pipeline/backup.py --approve` approves exactly
   that setup. Only you run this; Claude is denied it.
4. From then on every `./run.sh` syncs. By hand:
   `.venv/bin/python -I src/pipeline/backup.py` (`--dry-run` to
   preview). Claude may run this once the setup is approved; any change
   to the setup needs a new approval. A sync prints counts only;
   `--check` and approval show the source and destination paths.
   Syncing only adds and updates files (unless you turn `mirror` on).
5. `--revoke` removes the approval; also yours only.

## Privacy

- Nothing from the data is committed: no names, rows or results.
- Processing is local. When Claude helps with analysis, it reads only the
  pseudonymized copies and the reports, never the raw export or real
  names. The one way back is `src/pipeline/reveal.py <code>`, which shows
  a single name and asks you each time Claude runs it.
- The committed `.claude/settings.json` and guard hook enforce this for
  any user: raw data and real names are denied, so are the usual outbound
  routes (network tools, web, browser, connectors), and Claude can't
  change the rules, the hook or the backup approval. Claude Code's OS
  sandbox backs this up: shell commands can't read the raw export or the
  private folder (except the committed pipeline scripts) and have no
  network beyond the Python package index. Your own paths (such
  as the backup folder) go in the gitignored `.claude/settings.local.json`.
- Claude Code keeps every session's transcript; CLAUDE.md asks Claude to
  list them at the end of each session so you can delete them.

Project context and decisions: `CLAUDE.md`; your own context:
`data/owner/context.md` (see [Working with Claude Code](#working-with-claude-code)).

## About

Built by [Omer Geiger](https://omergeiger.com) with Claude Code. More
projects and writing on [omergeiger.com](https://omergeiger.com).

## License

MIT (see `LICENSE`). `reference/he_50k.txt` keeps its own license, CC
BY-SA 4.0 (see `reference/README.md`).

Not affiliated with or endorsed by LinkedIn. LinkedIn is a trademark of
LinkedIn Corporation; the name is used here only to say which data the
tool reads.
