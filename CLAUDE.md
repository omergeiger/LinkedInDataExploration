# LinkedIn Data Exploration

Explore a LinkedIn data archive ("Download your data", the full archive)
locally and privately: pseudonymize it, then analyze it. This file holds
the rules for any user of the repo. The owner's personal context (status,
next step, their export, their setup and decisions) lives in the folder
`data/owner/`: gitignored like all of `data/`, covered by the backup.
Only `context.md` there is imported, when it exists; longer material sits
beside it and is read when needed:

@data/owner/context.md

A new owner copies the invented mock owner's `data_mock/owner/context.md`
there and replaces every answer, or leaves it out: a distributed copy has
no owner folder. **If `data/owner/context.md` is missing,** Claude offers
once, early in the session, to create it from that example with the user,
filling in only what the user tells it (never values read from the data)
and leaving no mock answer in it. The offer
says what it is for: the user's purpose, where the work stands and the
next step, their export, setup and decisions, so each new session picks
up where the last one stopped without being told again. A "no"
stands for that session; Claude doesn't ask again in it.

## Standing directive: account-agnostic (decided 2026-12-08)

The whole repo must work for any LinkedIn account: drop a new archive in
`data/raw/`, run the pipeline, get the same reports. Apply this to every
change.

- **No account values in code or docs:** no names, companies, codes,
  dates or counts from one export. The owner comes from `Profile.csv`;
  the export folder and its date are found, not hardcoded.
- **Any file or column may be missing:** another account's export can
  lack files (Jobs, Shares, Hebrew text, ...). Scripts skip what is
  absent and say so in the report, and must not crash on it: each case
  found so far is a check in `check_mock.py`, and a new one becomes one.
- **Date ranges and formats come from the data,** never fixed years or
  "since" dates.
- **Language support is an add-on:** Hebrew handling activates when
  Hebrew is present; the Hebrew word list ships with the repo
  (`reference/he_50k.txt`), and nothing fails without it.
- **Thresholds are named constants** at the top of a script, not
  numbers tuned to one export.
- Only `data/owner/` (gitignored) holds one owner's context and setup
  (`context.md`, `backup.toml`); code, README, this file and generated
  reports speak of "the account owner" / "me". Before each commit, check
  the staged files carry no owner context (names, paths, accounts,
  tools, private decision lists).
- **Nothing tracked describes one account (decided 2026-12-13).** That
  covers values and also what is derived from them: inferred column
  kinds, fill rates, which optional files an account has. The committed
  `reference/linkedin_data_model.md` holds LinkedIn's format only (files,
  columns, join keys), maintained by hand; the per-account model with
  kinds is generated into `data/derived/`.

## Standing directive: session logs (any user of this repo, 2026-12-08)

Claude Code saves every session verbatim in
`~/.claude/projects/<repo path with / as ->/<session-id>.jsonl`: every
file Claude read, every command output, every name it was told. Here
that means other people's messages (even pseudonymized ones still carry
context), any name shown by `reveal.py`, and anything a script printed.
The repo's privacy rules mean little if those logs stay around.

- **At the end of every session,** Claude lists this repo's session logs
  (path, date, size) and asks the user to delete them. It names what
  sensitive material the session touched (messages read, codes
  revealed, raw data a script printed by mistake).
- **Deleting a log means that session can't be resumed,** so it's done
  only when the work is finished and committed. Claude says this when
  asking.
- **Claude never deletes logs itself.** It hands over the command
  (e.g. `! rm ~/.claude/projects/<dir>/<session-id>.jsonl`), and the
  user runs it.
- **Mid-session slips count:** if Claude reads or prints something it
  shouldn't have (a real name, raw data), it says so at once and adds
  it to the end-of-session list.

## The 2026-12-20 cutoff

LinkedIn's help page "Download your account data" (a1339364): "Beginning
December 20, 2026, we will update the connections export ...".

- **Removed from exports after the cutoff:** email address, current
  company, title. **Kept:** name, profile URL, connection date.
- Before the cutoff, an email is included only if that connection's
  privacy settings allow it.
- So an export made before the cutoff can't be downloaded again with
  company and title: treat `data/raw/` as irreplaceable. The scripts
  also run on post-cutoff exports and say which sections they skip.

Verified 2026-12-04. Sources:
- https://www.linkedin.com/help/linkedin/answer/a1339364/downloading-your-account-data
- https://tech.yahoo.com/social-media/articles/until-december-20-export-full-190540642.html

## Getting the data

Me > Settings & Privacy > Data Privacy > Download your data > the larger
archive (all categories). It arrives in parts within about a day; download
links expire after 72 hours. Keep the zip untouched in `data/raw/`;
`run.py` unzips it to `data/raw/export_<YYYY-MM-DD>/`. Only
`data/raw/.gitkeep` is tracked; every other folder is made by the run.

## What an archive contains

About 50 CSV files. File names contain spaces (LinkedIn's names); leave
them as they are, scripts quote paths. Full schema:
`reference/linkedin_data_model.md`.

- `Connections.csv` - First Name, Last Name, URL, Email Address, Company,
  Position, Connected On. Email Address, Company and Position only in
  exports made before the cutoff. A "Notes" preamble precedes the
  header. Rows with no name or URL are likely closed accounts.
- Own activity: `Shares.csv` (posts), `Comments.csv`, `Reactions.csv`,
  `InstantReposts.csv`, `Rich_Media.csv`, `SearchQueries.csv` (unquoted
  commas; the loader folds extra fields), `Saved_Items.csv`.
- People links: `Invitations.csv`, `Endorsement_*_Info.csv`,
  `Recommendations_*.csv`, `Member_Follows.csv`, `Company Follows.csv`.
  Profile URLs come in two formats (with and without `https://`);
  `common.norm_url` makes them join.
- Messages: `messages.csv` (full text of the owner's LinkedIn messages)
  and other `*_messages.csv`.
- Profile and career: `Profile.csv`, `Positions.csv`, `Education.csv`,
  `Skills.csv`, `Jobs/`.
- Account and ads: `Logins.csv`, `Security Challenges.csv`, `Receipts_v2.csv`,
  `Verifications/Verifications.csv`, `Private_identity_asset.csv`, `Ad_Targeting.csv`,
  `Inferences_about_you.csv`, phone and email files (`ACCOUNT_FILES` in
  `src/lib/common.py`). Only their first line is read, for the data
  model, and only known LinkedIn headers from it are shown; never copied
  to the pseudo folder or loaded for stats.

The export lists only the owner's own connections, not who is connected to
whom: no real network graph (a star around the owner). It supports
grouping by company, role, seniority, connection date.

## Data layout

- `data/` is never under source control. Git holds code and docs only:
  no names, numbers or results from the data in code, docs or commits.
- `data/raw/` - the export as downloaded. Pipeline scripts read it; Claude
  never does.
- `data/derived/pseudo/` - pseudonymized copies of every CSV file except
  the account files and any message file skipped for a missing column
  (people as codes like P0042, the owner = ME) and
  `leak_report.md`. Files no rule covers are scrubbed in full, headers
  included, and listed in the leak report for review (the data model
  shows only headers that are known or come through scrubbing
  unchanged). A rerun removes pseudo files with no source in the
  current export and lists them in the leak report. Claude reads these.
- `data/derived/eda/` - the broad report and charts. Claude reads these.
- `data/derived/analysis/` - `inbox.md`, `ties.md`, `job_search.md`
  (codes only, pseudonymized message previews). Claude reads these.
- `data/derived/data_model.md` and `data_model_stats.md` - the schema of
  this export (with kinds inferred from its values, ending with any file
  or column not yet in the committed `reference/linkedin_data_model.md`),
  and rows, fill rates, join coverage. Nothing writes the committed
  schema: the owner adds new files or columns there by hand, and to
  `mock_export.py` so the mock keeps covering it.
- `data/derived/private/` - real names: `code_table.csv`, `people.md`
  (who the owner knows at companies, by `src/pipeline/people.py`), `replaced_words.csv`,
  `review_sample.md`. For the owner only; Claude never reads it.
- `reference/he_50k.txt` (tracked, outside `data/`) - public Hebrew
  word-frequency list (hermitdave/FrequencyWords, CC BY-SA 4.0), a fixed
  snapshot committed unmodified on 2026-12-13 so every clone and check
  uses the same list; source, checksum and purpose in
  `reference/README.md`. Path: `HE_WORDS` in `src/lib/common.py`.
- Before the first commit of any new file type, check `.gitignore`
  covers the data (`git status --ignored`).

`data_mock/` mirrors `data/` for an invented account (decided
2026-12-13): `data_mock/owner/` holds the mock owner's `context.md` and
`backup.toml` (tracked; they are the examples a new owner copies to
`data/owner/`, so there is no separate template folder),
`data_mock/raw/` the shipped mock zip (tracked, built by
`src/mock_utils/make_mock_zip.py`; it has every file and column of the
committed schema, and `check_mock.py` holds the two together),
`data_mock/derived/` what `./run.sh --mock` makes (gitignored). Every
value is invented, so Claude reads all of it, `private/` included. A
mock zip carries `MOCK_EXPORT.txt`; `run.py` refuses it in `data/raw/`
and refuses a zip without it in `data_mock/raw/`. The data/raw deny
patterns match the real path only (`data/raw` after a space, `/`, a
quote, ...), not `data_mock/raw`; the `raw/export` and `export_*/*.csv`
patterns still catch the mock's unzipped folder.

## Privacy rules (decided 2026-12-06 to 2026-12-08)

- **Claude never reads raw data or real names.** It reads the pseudo
  copies (message text included) and the reports, and may run
  `src/pipeline/reveal.py <code>` when the user's question needs a name.
- **Enforced** (2026-12-08) by the committed `.claude/settings.json` and
  the guard hook `.claude/hooks/guard.py`; the owner's own paths (the
  backup folder) are in the gitignored `settings.local.json`:
  - deny Read and Bash on `data/raw/`, `data/derived/private/`, the code
    table and the review files;
  - deny inline code that reaches raw data or the name registry
    (`import pseudonymize`, `build_registry`, `C.RAW`, `C.read`,
    `C.PRIVATE`), and Python script files outside `src/` (throwaway
    analysis is inline `python -I - <<EOF` on the pseudo copies, or a
    committed `src/analysis/` script);
  - the hook reads the Python file of every `python … file.py` command
    before it runs (inline code and other interpreters are left to the
    deny patterns): outside `src/`, one that reaches raw data is denied;
    a `src/` file changed since the last commit that reaches raw data,
    and any changed `src/pipeline/` file, asks the owner first; a
    `src/pipeline/` path that resolves elsewhere (`..`, a symlink) is
    denied, since the sandbox exclusion matches the command text only.
    It reads the named script only, not the `src/lib/` modules it
    imports, and recognizes commands by their shape (a quoted `>` counts
    as a redirect);
  - the hook denies writes to protected files by their actual targets
    (every redirect form, also without spaces; `sed -i`, `rm`, `mv`,
    `git checkout`, ...; `cp` and `rsync` by their destination only, so
    copying from a protected file is allowed), and fails closed: if it
    errors, the owner is asked;
  - **the sandbox** (Claude Code's OS-level sandbox for shell commands):
    reads of `data/raw/` and `data/derived/private/` are blocked for
    every command except the committed pipeline scripts
    (`src/pipeline/*`, run unsandboxed, as a plain command: chaining or
    a redirect puts a command back in the sandbox). The blocked reads
    come from the `Read(...)` deny rules above, which Claude Code applies
    to the sandbox too (checked 2026-12-08). Network only to the Python
    package index (pip still fails there: the proxy breaks TLS checks);
    no escape hatch (`allowUnsandboxedCommands: false`);
  - `reveal.py` asks each time;
  - settings, the hook, `backup.py` and the backup approval are locked
    against Claude's edits; only the owner changes them, and only the
    owner approves or revokes a backup setup.
  Not airtight against every trick; it catches accidents and drift.
  Don't work around it.
- **Threat model (decided 2026-12-12):** the
  guarantees cover real LinkedIn exports and Claude's accidents. They
  don't cover a crafted export or a tampered machine. Accepted limits:
  - a file named after a person keeps its name in the pseudo copy, the
    leak report and the data model (LinkedIn names its own files);
  - `CONVERSATION ID` and `DATE` in message files pass through unchanged
    (LinkedIn fills them with its own ids and timestamps);
  - the hook reads only the named pipeline script, not the `src/lib/`
    code it imports (a changed `src/` file still asks the owner, and
    commits are reviewed);
  - the backup runs `rsync` from `PATH`, which the approval doesn't pin;
  - the hook takes a quoted `>` as a redirect (it errs on the safe
    side), and a hook that fails to start lets the command run;
  - a `data/owner/backup.toml` that is valid TOML but the wrong shape gives a
    traceback (the owner writes that file).
- **Patterns read the whole command, message text included:** a commit
  message or `echo` that names a protected path or word is blocked too.
  Stage protected files with a separate `git add`, and word commit
  messages without the patterns. Changes to locked files are staged in
  the gitignored `review/proposed/` and applied by the owner. The folder
  exists only while an edit waits: once it is applied and committed,
  Claude deletes `review/` altogether.
- **Local only, enforced:** whatever Claude reads goes to Anthropic and
  the session logs, nowhere else. Denied: shell network tools, pushes,
  the GitHub CLI, web search and fetch, the browser, artifacts, and the
  claude.ai connectors (also switched off with `disableClaudeAiConnectors`).
- **Session logs:** see the standing directive above.
- **Backup** (`src/pipeline/backup.py`): copies `data/` to the folder set
  in `data/owner/backup.toml` (gitignored; example:
  `data_mock/owner/backup.toml`; no config means no backup). The owner approves the exact setup once with
  `! .venv/bin/python -I src/pipeline/backup.py --approve`; Claude may
  then run `backup.py` after changes to `data/`, to that setup only. Any
  change to the setup (destination, source, mirror, exclusions, or where
  the `*` resolves) needs a new approval: the approval binds the
  resolved setup, so rewording the config without changing what it
  resolves to keeps it. No expiry; the owner's `--revoke` removes it. A
  sync prints counts only; `--check` and approval show the source and
  destination paths. Claude never reads the backup folder.

## Pseudonymization (`src/pipeline/pseudonymize.py`, `src/lib/hebrew.py`)

- Every person in the export gets a stable code (P0042; the owner = ME),
  keyed by profile URL, else name. New people get new codes on re-runs.
- Senders LinkedIn won't name ("LinkedIn Member": closed accounts, out
  of network, sponsored) get a code per conversation, U + 6 hex
  (2026-12-08). Analyses leave U-codes out of contacts and ties and count
  them as mass mail.
- Name, URL, From/To and conversation-title fields become codes; emails
  and phones in Connections and job files are dropped.
- Free text (messages, posts, comments, searches, invitations,
  recommendations): emails, phones, links become [EMAIL], [PHONE], [URL]
  (profile links become the person's code). Dates are never treated as
  phones, and a phone right after a date is still caught. Links without
  `https://` count when they have a path (`example.museum/page`, also all
  caps); a bare domain (`Booking.com`), file or language names
  (`Node.js/React`) and Titlecase words (`Sr.Manager/Lead`) stay.
- Columns that are not free text (company, title, ...) get the same
  email, phone and link rules plus known full names (2026-12-08).
  In message files every column but `CONVERSATION ID` and `DATE` gets
  them. Every file's headers get them too, so an unexpected header never
  passes; LinkedIn's own headers come through unchanged. The leak report
  checks every header and column for full names left.
- The owner counts as a participant of every text in their own export:
  their first or last name alone becomes ME in every column, free text
  or not; headers keep their words.
- The data model and stats show a column only if it is a known LinkedIn
  header (listed in the committed `reference/linkedin_data_model.md`) or
  appears unchanged in the scrubbed pseudo copy; others are counted, not
  shown. The list of new columns follows the same rule, so a new
  LinkedIn column is added to the committed file by hand.
- A message file without `CONVERSATION ID` or `FROM` can't be coded
  safely: it is skipped (not copied) and the leak report lists it.
- Names, English and Hebrew alike: full names everywhere; a single first
  or last name only for people in the same conversation. The people a
  row is about (recommendation, invitation, note) count as its
  participants. Self-introductions ("My name is X", "I'm X from",
  "שמי X") hide X even for people absent from the export. Accepted gaps:
  a lone first name of someone outside the conversation, and any name of
  someone who appears nowhere else in the export (e.g. a person searched
  for or mentioned in passing).
- Hebrew: names and Hebrew words are compared by consonant skeleton, so
  defective and full spelling match (דנה / דאנה = Dana); one-letter
  prefixes (ו ה ב ל מ ש כ) are stripped; the top 500 common Hebrew words
  are never replaced. Names of one consonant (Eli, Avi) are not matched.
- Tried and dropped: the spaCy name detector (mostly false hits) and the
  "any name word" rules (two consonants match 69% of all possible
  patterns, so they hid ordinary words).
- Checks: `data/derived/pseudo/leak_report.md` (counts, Claude reads);
  `replaced_words.csv` and a 50-message `review_sample.md` (30 with
  replacements across the 6 rule types, 20 without, half Hebrew) in
  `private/` for the owner to review. `--seed N` re-draws the sample.

## How to run

The owner runs `./run.sh` (sets up `.venv`, then `src/pipeline/run.py`).
Claude runs `.venv/bin/python -I src/pipeline/run.py` as a plain command,
so it matches the sandbox exclusion: a wrapper or chaining would put the
pipeline back in the sandbox. `run.py` unzips the newest Complete zip in
`data/raw/` once (safe extraction; none with `LINKEDIN_EXPORT` set), runs
the steps below in order (stops if pseudonymizing fails; other failures
don't stop the rest), syncs the approved backup (`--no-backup` skips it;
skipped when an override is set), and writes the start page
`data/derived/index.md` (counts and paths only; Claude reads it). The
steps one by one (`--mock` runs them on `data_mock/` instead):

```
.venv/bin/python -I src/pipeline/pseudonymize.py   # pseudo copies, leak report, private review files
.venv/bin/python -I src/pipeline/schema.py         # data/derived/data_model.md + stats
.venv/bin/python -I src/pipeline/people.py         # the private people file (real names)
.venv/bin/python -I src/analysis/eda.py            # data/derived/eda/report.md + charts
.venv/bin/python -I src/analysis/inbox.py          # data/derived/analysis/inbox.md
.venv/bin/python -I src/analysis/ties.py           # data/derived/analysis/ties.md
.venv/bin/python -I src/analysis/job_search.py     # data/derived/analysis/job_search.md
```

Layout: `src/lib/` shared code (no outputs), `src/pipeline/` prepares the
data (the only scripts that read `data/raw/`), `src/analysis/` reads the
pseudo copies only, `src/mock_utils/` holds everything about mocks:
`mock_export.py` makes a mock export with invented data (tests),
`make_mock_zip.py` builds the shipped one,
`check_mock.py` the checks, `app_screenshots.py` the README screenshots
(mock only; refuses while `data/` holds files; runs only as a one-off
`sandbox.excludedCommands` entry in `settings.local.json`, added by the
owner with `data/` moved out and removed right after). `eda.py` is the broad overview; each specific
question gets its own analysis script. Every number the reports show is
computed in `src/lib/insights.py` (pure functions over the pseudo copies,
thresholds as named constants at its top); the analysis scripts only
format it, and the app (below) uses the same functions, so the two can't
drift apart. `LINKEDIN_EXPORT` and
`LINKEDIN_DERIVED` point at another export and output folder. A real
export belongs in `data/raw/` only: an export elsewhere is not covered by
the deny rules or the sandbox, so the override is for mock exports
(decided 2026-12-08); `./run.sh --mock` sets it for the shipped mock. Only `src/pipeline/` looks up the export folder;
importing `src/lib/common.py` does not.

Backup by hand: `.venv/bin/python -I src/pipeline/backup.py` (once
approved). Rebuild the shipped mock zip with `make_mock_zip.py` when
`mock_export.py` changes. Python: `.venv` from `requirements.txt` (pandas, matplotlib). Company
names are used as they are (no normalization). Reports are never
published to an artifact or outside service.

**Checks:** `.venv/bin/python -I src/mock_utils/check_mock.py` runs the whole
pipeline on mock exports (full, post-cutoff, sparse, an unknown file)
and checks the privacy and robustness guarantees, the `--mock` run, the
folder guard, and that the shipped zip matches a fresh build; every bug
or leak found becomes a check there. Run it before every commit that
touches `src/`.

## Streamlit app (decided 2026-12-13)

A local presentation layer over the derived data, built around the
questions an owner has of their export (who am I neglecting, what's
waiting on me, who do I know where I want to work, what does my network
look like, how visible am I, what does LinkedIn think I am, can I trust
this data). Tab 1 is an overview with the items that matter now; the
other tabs go by purpose: Network, Relationships, Inbox, Job search,
Presence, Data & privacy.

- Code in `src/app/`; numbers from `src/lib/insights.py`, never a second
  copy of the logic.
- Reads `data/derived/` (`LINKEDIN_DERIVED` respected), never `data/raw/`.
- Real names: an owner-only "Show real names" toggle in the sidebar, off
  by default and never saved. `src/app/names.py` is the only app code
  that reads the code table, and only while the toggle is on; every tab
  shows a person through one label function. Claude never runs the app
  on real data; the app checks run on mocks only and verify no name
  shows with the toggle off.
- Launch: `./run.sh --app` (pipeline, then the app) or `./run.sh
  --app-only` (the app on the existing output); `--mock` for the mock.
  Fixed port 8501; `run.sh` opens the default browser when Streamlit
  says the app is ready (`--no-browser` skips it).
- Served on 127.0.0.1 only, usage stats off (`.streamlit/config.toml`).
  Never deployed (no Streamlit Cloud or any other host).
- Checks: `check_mock.py` renders every tab headless through
  `src/mock_utils/app_probe.py` (Streamlit's AppTest) on the full,
  post-cutoff, sparse and no-conversation-id mocks, names off and on. The
  probe refuses `data/derived/`. A new tab or section that can be skipped
  gets a `says=` check for its skip message.
- Built and tested on the mock until the owner says otherwise.

## Conventions

- No em dashes; no spaces in file or folder names.
- Dates absolute (YYYY-MM-DD).
- Commit as we go, one commit per logical update.
- `README.md` describes the repo for a human reader.
- Squash the history into one fresh commit when the owner approves a
  finished piece of work, and before the repo is ever published
  (`publishing-repo` skill). The squashed commit carries the owner's name
  and the GitHub noreply email from their git config, never a personal
  address.

## Release (decided 2026-12-14)

- The repo goes public by flipping this repo's visibility, not through a
  new repo: every commit ever pushed (the squashed ones too, still
  reachable by SHA) was scanned and is clean, and GitHub was checked for
  other branches, tags, PRs, issues, releases and Actions runs first.
  Every later force-push leaves its old commit reachable, so it must be
  clean too.
- License MIT; `reference/he_50k.txt` stays CC BY-SA 4.0. The README
  says the project isn't affiliated with LinkedIn.
- Outward steps (`gh`, `git push`, visibility) are run by the owner;
  Claude prepares the commands.
