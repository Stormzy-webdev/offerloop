# Offerloop

Local job-application helper: paste a job advert, get a scored analysis and a fact-checked
tailored CV PDF, mark it applied. Success test: paste to sendable PDF in under 3 minutes of
attention, on one screen.

Full brief: `private/brief.md` (gitignored). Approved Phase 1 plan: `private/phase1-plan.md`.
Read them when a task touches scope, data model, scoring, tailoring or the launcher.

## Current state

Phase 1 is built and in daily use: paste an advert, get a scored analysis, review the tailored CV, make the PDF,
mark it applied. Around it: the Master CV (versioned facts), a pipeline board, history, stats, an answer bank, people
and follow-ups, notes, daily backups, an optional daily reminder and a desktop launcher. A demo build that runs without
the backend exists but isn't online yet.

- **Start at `private/tasks/README.md`:** where we are, what's next, standing rules, demo and screenshot commands.
  One task per chat, so the context stays small. Finished task files are in `private/tasks/done/`.
- **What's planned, for readers of the repo:** `docs/ROADMAP.md`. Keep it in step with the task list.
- **The history of what was built, in order:** `docs/BUILD_LOG.md`.
- **Principles:** [docs/DESIGN.md](docs/DESIGN.md) (the paper and ink look, calm copy, less text, how to measure it)
  before any change to what's on screen. [docs/SECURITY.md](docs/SECURITY.md) (what we protect and the rules for it)
  before touching `private/`, the database, the Claude engine or anything that gets pushed.
- **Screenshots and demo data use fictional people only:** `backend\.venv\Scripts\python scripts\load_demo.py <empty folder>`,
  then serve with `OFFERLOOP_DATA_DIR` set to that folder.
- The exported PDF must match the original CV layout in `private/cv-source/`.
- Not in scope: scraping, automatic job search, filling in forms, sending anything for the user, accounts, cloud sync.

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
- At most 2 pages. To fit, code cuts bullets that share no skill or topic with the advert first (then the user's
  trim-first projects), and never the never-trim ones or a bullet the user pinned with "Keep this".

Checks (`domain/cvrules.py`)
- After Claude replies, code repairs what it can for free (a missing role or project, an empty heading, a role's coding
  bullet), then checks the rules above. If any still fail, Claude gets ONE retry with the failures listed. The retry
  counts as a call. Failures that remain are shown in the "Before you send" checklist on the Job screen (`domain/checklist.py`), never hidden.
- Advice only (the checklist shows it, nothing is blocked): a skill in wording Claude changed that no job or project
  shows you using, or only a basics-level fact does (`config/weak_evidence.txt`); a headline that repeats a skill already in the
  job title. The title used for the headline check and the PDF file name drops clutter like "- Hybrid" or "(Contract)"
  (`config/title_suffixes.txt`).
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

- Frontend calls the backend **only** through `frontend/src/api/client.ts`. It hands over to `backend.ts`
  in the real app and `demoClient.ts` in the demo build, so a new call needs adding to both.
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
