# Offerloop

Local job-application helper: paste a job advert, get a scored analysis and a fact-checked
tailored CV PDF, mark it applied. Success test: paste to sendable PDF in under 3 minutes of
attention, on one screen.

Full brief: `private/brief.md` (gitignored). Approved Phase 1 plan: `private/phase1-plan.md`.
Read them when a task touches scope, data model, scoring, tailoring or the launcher.

## Current phase

**Phase 1, steps 1e (PDF + applied) and 1f (desktop launcher) built, waiting for the user's check.** 1a–1d done. 1f: `launcher/` (setup.ps1 with -WhatIf, launch.pyw, make_icon.py + offerloop.ico), `serve.py` (free port, run.json, idle shutdown), `lifecycle.py` + `api/system.py` (heartbeat, Quit), `startup.py` (Start with Windows shortcut). The launcher passes its own token in OFFERLOOP_TOKEN because the venv's pythonw.exe is a redirector (PIDs differ). Added after 1f: `tracking.py` (statuses after applying, Not applying, follow-ups, weekly goal, home summary, rail tabs/tags), `backup.py` (daily, last 14), re-analyse prompt when the Master CV changed, keyboard review (J/K/A/O), PDF preview, folded Master CV cards, tailored headline review (`headline_state`, `final_headline`), recruiter message (fact-checked; advert names allowed). Old app's 11 jobs imported 2026-12-17 (`scripts/import_old_app.py`, `importer.py`; read-only, safe to re-run). 2026-12-17: "Paper & ink" redesign, dark by default (`theme/tokens.css`, `theme/theme.ts`, Geist fonts): top bar with theme switch, home screen, rail search (`/`) and score tiles, Job screen with step tracker, the CV as a paper page with tracked changes (`job/diff.ts`) and margin notes, sticky action bar (`SendBar`). Then: private job notes (migration 0002), copyable follow-up message (code-built), CSV export (`csv_export.py`). 1e: `pdf/` (template measured from the original CV, Edge printing, 2-page cut, readability), `exports.py` + `api/exports.py` (make PDF, open, show folder, mark applied with sent copy + follow-up +7d, undo), job list sorted by freshness, SendBar in the Tailored CV panel. Next after the check: 1f launcher. Left over: restyle Master CV and Settings. The exported PDF must match the original CV in `private/cv-source/` exactly.
**Work is split into task files. Start at `private/tasks/README.md` (index, standing rules, demo and screenshot commands). One task per chat, so the context stays small.** Built so far (batches 1 to 5 of the old `private/improvements-plan.md`), waiting for the user's check: Batch 1: duplicate paste opens the saved job, delete a job, skills headings are labels in the fact check, guessed titles, Master CV change banner (`cv/diff.py`), analyse waiting jobs. Batch 2: rules checklist (`domain/rules.py`, `config/tailoring.toml`), Fit to one page, re-analysis keeps decisions, cover note (schema v3, prompt v3). Batch 3: answer bank (migration 0003), people and Message sent (0004), expired and withdrawn statuses, Pipeline screen, History, Copy follow-up from Home. Batch 4: skill gaps card, Stats and "Where am I stuck?" (`insights.py`, `tracking.stats`, `config/insight.toml`). Batch 5: Master CV version history with Restore, `?` shortcuts overlay, Vitest (`npm --prefix frontend test`), interview Prepare card. Left for the user's OK: GitHub repo and CI, README and hosting, Phase 5 demo mode, XP and streak, Claude-adapted answers, Phase 4 interview questions.
Screenshots use fictional data only: `backend\.venv\Scripts\python scripts\load_demo.py <empty folder>`, then serve with `OFFERLOOP_DATA_DIR` set to that folder. Stop for a user check after 1c and after 1e.
Steps: 1a foundations · 1b master CV facts · 1c AI engine · 1d core flow · 1e PDF + applied · 1f desktop launcher.
Update this line when a step is done.

## CV tailoring rules

One source in code: the prompt (`ai/prompt.py`), the checks (`domain/cvrules.py`) and the trimming
(`pdf/render.py`). Keep this list, the prompt and the checks in step. The user's own choices (the degree
sentence, which projects stay near the top, what to trim first) live in `private/cv_rules.toml`, never in
shared code or this file.

Content
- Use only facts from the Master CV. Never invent. What the advert asks for and the facts don't show is a gap in the
  output, not a line on the CV.
- Headline: "<exact job title> – <2 or 3 of the job's main skills the user really has>", with an en dash.
- Profile: one item, at most 4 lines, one voice (no "I" or "my"), what the user brings to THIS role. A missing hard
  requirement such as a CS degree is said positively, never as what they lack.
- Map every duty AND requirement in the advert to evidence. Duties (demos, documentation, AI-assisted
  development) count as much as requirements.
- If the advert mentions AI tools or AI-assisted development, Claude Code goes in a skills line and the profile
  (only if a fact says the user uses it).
- Use the advert's own words where they are true. Keep every number.

Structure
- Never drop a job or project from the Master CV. Reorder instead, most relevant to the company's product first.
- Never cut a role's coding bullet: every role shows something the user built.
- Every project has at least one bullet. No heading with nothing under it.
- Bullets never repeat the role, project name, dates or stack (the template prints them).
- No nested sub-bullets. One idea per bullet.
- Skills: the advert's keywords first, the rest cut, at most 4 lines.
- At most 2 pages. To fit, code trims the user's trim-first projects first and never the never-trim ones.

Checks (`domain/cvrules.py`)
- After Claude replies, code repairs what it can for free (a missing role or project, an empty heading, a role's coding
  bullet), then checks the rules above. If any still fail, Claude gets ONE retry with the failures listed. The retry
  counts as a call. Failures that remain are shown in the "Before you send" checklist on the Job screen (`domain/checklist.py`), never hidden.
- The same checks run on the final wording (the user's Accept and Keep decisions applied) every time a job is shown.
- Regression test: `backend/tests/test_one_shot_cv.py` (invented advert and person).
## Stack

- Backend: Python 3.12 (run via `py`, not `python`), FastAPI, SQLite, venv in `backend/.venv`.
- Frontend: React + TypeScript (strict) + Vite in `frontend/`.
- PDF: HTML template printed by Playwright using installed Edge (`channel="msedge"`).
- Backend serves the built frontend on one port, bound to 127.0.0.1 only.
- Windows only. Use `pathlib` for every path.

## Privacy rules (non-negotiable)

- Everything personal lives in `private/`: CVs, facts, database, exports, logs, backups, brief.
- Never commit, print or screenshot anything from `private/`. Check `git status` before each commit.
- Tests, screenshots and demo data use fictional people only (`backend/tests/fixtures/`).
- Never put the user's contact details in code, config or test files.

## Working rules

- Small commits with clear messages. Commit only what the current step needs.
- Readable code for a junior developer; comment anything non-obvious. The user must be able
  to explain every part in an interview.
- Ask before installing anything globally or anything that costs money.
- **AI calls use the user's Claude Pro subscription only.** Never add or default to a
  pay-per-token API path. ClaudeCodeEngine checks `claude auth status` is a claude.ai
  login before every call and strips all billing env vars (`_BILLING_ENV`).
  Project-local installs (venv, `npm install` in `frontend/`) are fine.
- If part of the brief is a bad idea or there is a simpler way, say so before building it.

## Architecture rules

- Frontend calls the backend **only** through `frontend/src/api/client.ts` (the Phase 5 demo swaps it).
- Database changes only through numbered migrations in `backend/offerloop/migrations/`.
- All AI calls go through the `AIEngine` interface (`backend/offerloop/ai/`).
  ClaudeCodeEngine runs `claude -p` with the prompt on stdin, from `private/claude-workdir/`,
  without `ANTHROPIC_API_KEY`, `CREATE_NO_WINDOW`, in a worker thread. Never `--bare`
  (it skips the subscription login).
- Claude is only called when the user clicks. One call at a time, queued. Daily limit counts retries.
- The analysis reply schema has one source: the Pydantic model in `ai/schema.py`.
  TypeScript types are generated from it; a test checks they are in sync.
- Scores, verdicts, freshness dates and fact checks are computed in code, never by Claude.
- Tunable numbers (weights, thresholds, banned words, term aliases) live in `config/`.

## Commands

- Dev (live reload, backend + Vite): `powershell -File scripts/dev.ps1`
- Backend tests: `backend\.venv\Scripts\python -m pytest backend/tests`
- Frontend type check: `npm --prefix frontend run typecheck`
- Frontend unit tests: `npm --prefix frontend test`
