# Build log

How Offerloop was put together, in the order it happened. The rules for working on it live in `CLAUDE.md`.

## Phase 1: paste a job, get a PDF, mark it applied

Steps: 1a foundations, 1b master CV facts, 1c AI engine, 1d core flow, 1e PDF and applied, 1f desktop launcher.
Each step stopped for a check before the next one started.

The notes below were kept in `CLAUDE.md` while the work was going on. They are unedited.

**Phase 1, steps 1e (PDF + applied) and 1f (desktop launcher) built, waiting for the user's check.** 1a–1d done. 1f: `launcher/` (setup.ps1 with -WhatIf, launch.pyw, make_icon.py + offerloop.ico), `serve.py` (free port, run.json, idle shutdown), `lifecycle.py` + `api/system.py` (heartbeat, Quit), `startup.py` (Start with Windows shortcut). The launcher passes its own token in OFFERLOOP_TOKEN because the venv's pythonw.exe is a redirector (PIDs differ). Added after 1f: `tracking.py` (statuses after applying, Not applying, follow-ups, weekly goal, home summary, rail tabs/tags), `backup.py` (daily, last 14), re-analyse prompt when the Master CV changed, keyboard review (J/K/A/O), PDF preview, folded Master CV cards, tailored headline review (`headline_state`, `final_headline`), recruiter message (fact-checked; advert names allowed). Old app's 11 jobs imported 2026-12-17 (`scripts/import_old_app.py`, `importer.py`; read-only, safe to re-run). 2026-12-17: "Paper & ink" redesign, dark by default (`theme/tokens.css`, `theme/theme.ts`, Geist fonts): top bar with theme switch, home screen, rail search (`/`) and score tiles, Job screen with step tracker, the CV as a paper page with tracked changes (`job/diff.ts`) and margin notes, sticky action bar (`SendBar`). Then: private job notes (migration 0002), copyable follow-up message (code-built), CSV export (`csv_export.py`). 1e: `pdf/` (template measured from the original CV, Edge printing, 2-page cut, readability), `exports.py` + `api/exports.py` (make PDF, open, show folder, mark applied with sent copy + follow-up +7d, undo), job list sorted by freshness, SendBar in the Tailored CV panel. Next after the check: 1f launcher. Left over: restyle Master CV and Settings. The exported PDF must match the original CV in `private/cv-source/` exactly.
**Work is split into task files. Start at `private/tasks/README.md` (index, standing rules, demo and screenshot commands). One task per chat, so the context stays small.** Built so far (batches 1 to 5 of the old `private/improvements-plan.md`), waiting for the user's check: Batch 1: duplicate paste opens the saved job, delete a job, skills headings are labels in the fact check, guessed titles, Master CV change banner (`cv/diff.py`), analyse waiting jobs. Batch 2: rules checklist (`domain/rules.py`, `config/tailoring.toml`), Fit to one page, re-analysis keeps decisions, cover note (schema v3, prompt v3). Batch 3: answer bank (migration 0003), people and Message sent (0004), expired and withdrawn statuses, Pipeline screen, History, Copy follow-up from Home. Batch 4: skill gaps card, Stats and "Where am I stuck?" (`insights.py`, `tracking.stats`, `config/insight.toml`). Batch 5: Master CV version history with Restore, `?` shortcuts overlay, Vitest (`npm --prefix frontend test`), interview Prepare card. Left for the user's OK: GitHub repo and CI, README and hosting, Phase 5 demo mode, XP and streak, Claude-adapted answers, Phase 4 interview questions.
Screenshots use fictional data only: `backend\.venv\Scripts\python scripts\load_demo.py <empty folder>`, then serve with `OFFERLOOP_DATA_DIR` set to that folder. Stop for a user check after 1c and after 1e.
Steps: 1a foundations · 1b master CV facts · 1c AI engine · 1d core flow · 1e PDF + applied · 1f desktop launcher.
Update this line when a step is done.

## The hosted demo's code (25 December)

`npm --prefix frontend run build:demo` builds the app as plain files with invented data: `api/demoClient.ts` stands
in for the backend, changes live in memory, and `scripts/check_demo_build.py` fails the build if anything private
could be in it. `scripts/design/demo_tour.py` clicks through the result. Not deployed yet.

Fixed on the way, in the normal app too: the PDF preview was squeezed into the bottom action bar, and the bar's
buttons ran off the edge in a narrow window.

## Daily reminder (26 December)

Settings has a "Daily reminder" switch, off by default. On, it adds a Windows scheduled task that runs
`offerloop.remind` at 09:00: one notification with the number of follow-ups due and adverts closing soon, or
nothing at all. Offerloop doesn't need to be open. The task existing is the setting, so there's no migration.
