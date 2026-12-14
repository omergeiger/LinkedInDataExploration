# Owner context: the mock owner (every answer here is invented)

This is the context file of the invented mock account (Avery Mockowner, the owner
of the export in `data_mock/raw/`). It is also the example for your own: your
file is `data/owner/context.md` (gitignored, covered by the backup). `CLAUDE.md`
imports that file into every Claude Code session, so each session starts
knowing where the work stands. The repo works without it.

To make yours, copy this file there and replace every answer with your own,
or ask Claude to do it with you: Claude writes only what you tell it, never
values read from your data, and drops every mock answer. Each section starts
with a guide in italics; keep it or delete it.

Rules for the file:

- **Lean.** It is sent with every session and saved in every session log.
  Longer material goes beside it in `data/owner/` and is read when needed.
- **No data.** No names, codes, messages or results from your export.
- **Yours only.** A rule that would hold for any user belongs in
  `CLAUDE.md`, worded without your details.
- **Dates absolute** (YYYY-MM-DD). Drop sections you don't need.

## Purpose and tracking

*Why you exported your data and what you hope to learn. If you track the
work elsewhere (a task tool, notes), say where; progress logs belong there.*

Mock: see which former colleagues work at companies I might apply to. Tasks
are tracked in a notes app, not here.

## Current state (2027-01-16)

*What is done and what is in progress, in a few lines. Rewrite it at the end
of a session instead of appending to it.*

Mock: the pipeline ran on the 2027-01-15 export; reports read up to the
inbox. Ties report not reviewed yet.

## Next step

*What the next session should do first, and who does it (you or Claude).*

Mock: Claude walks me through `analysis/ties.md`; I decide which dormant
contacts to message.

## My export

*When you requested it, when it arrived, the folder under `data/raw/`, and
whether it was made before the 2026-12-20 cutoff (if so, it can't be
downloaded again with company and title: treat it as irreplaceable).*

Mock: requested 2027-01-14, arrived 2027-01-15, `export_2027-01-15`. Made
after the cutoff in the story, but the mock still carries company and title
so every report runs.

## My setup

*Where your session logs are, where the backup goes and who can see it,
whether the repo has a remote. Your backup config sits beside this file:
`data/owner/backup.toml` (example: `data_mock/owner/backup.toml`).*

- **Session logs:** `~/.claude/projects/<repo path with / as ->/`.
- **Backup:** mock: an encrypted external drive, only me.
- **Remote:** mock: none.

## My decisions

*Choices you made that are yours rather than general rules, each with its
date and reason.*

- 2027-01-15, mock: no backup to cloud storage; the drive is enough.

## Questions to explore

*The directions you want to look into.*

- Mock: which companies hold the most people I know well?
