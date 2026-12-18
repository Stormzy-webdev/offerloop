# Offerloop

A local app for a job search. Paste a job advert and get a match score, an analysis of what you
have and what's missing, and a **fact-checked, tailored CV as a PDF**. Then track the application
through to an offer.

I built it because a job search is repetitive and tailoring a CV by hand is slow, but I didn't trust
an AI to do it unsupervised: it adds skills you don't have. The point of Offerloop is to get the speed
of AI tailoring while **never letting a claim reach a sent CV that your own facts don't support**.

Built with Python, FastAPI, SQLite, React and TypeScript, and developed with Claude Code.

![Home screen](docs/screenshots/home.png)

![A job: score, gaps and the tailored CV with tracked changes](docs/screenshots/job.png)

*Screenshots use a fictional person and invented jobs.*

## What it does

- **Paste a job** (Ctrl+V anywhere). It's saved immediately, before any AI call, so nothing is lost.
- **Analyse** (one click, one Claude call): reads the advert, maps every requirement and duty to
  evidence in your Master CV, and drafts a tailored CV, a cover note and a message to the recruiter.
- **Review as tracked changes.** The tailored CV is a page of paper with changes shown like a
  document review: accept, keep your original wording, or edit each line (keyboard: J/K/A/O).
- **Make the PDF.** One ATS-readable page layout, at most two pages, with a readability check that
  reads the PDF back the way an applicant tracking system would.
- **Track it.** Statuses, follow-up reminders, a pipeline board, weekly goals, stats, and a
  "Where am I stuck?" check that stays quiet until there is enough data to mean something.

## Key decisions

**1. AI output is fact-checked in code.** Claude must cite the fact IDs each CV line is built from.
Code then checks every number, technology, employer, title and date in the line against those facts.
A line that claims something its facts don't say is **blocked** until you edit it, or override it
(which is logged). Whatever you haven't reviewed goes into the PDF in your original wording.

**2. Scores, verdicts and dates are calculated in code, never by the AI.** Claude only labels each
requirement as met, partial or missing. The weights and thresholds live in `config/`, so the same
advert always gives the same score, and each score records which rules produced it.

**3. It runs on a Claude subscription, not a pay-per-token API.** The AI engine runs the Claude Code
CLI (`claude -p`) behind an `AIEngine` interface, checks the login is a subscription before every
call, and strips any billing keys from the environment. Claude is only called when you click, one call
at a time through a queue, with a daily limit that counts retries. A manual mode lets you paste the
prompt into the Claude app instead.

**4. Local and private by design.** The backend binds to `127.0.0.1`, and everything personal (CVs,
database, exports, logs, backups) lives in a `private/` folder that is never committed. Tests, demo
data and screenshots use an invented person.

**5. Prompt injection is treated as a real risk.** Adverts are untrusted text. They're passed as
data, and anything in them that is aimed at an AI is quoted back to you as a warning, not followed.

**6. The frontend only talks to the backend through one module** (`frontend/src/api/client.ts`),
and the reply schema has one source (a Pydantic model that TypeScript types are generated from, with
a test that fails if they drift apart).

## Architecture

```mermaid
flowchart LR
    UI["React + TypeScript<br/>(api/client.ts)"] -->|"HTTP, 127.0.0.1"| API["FastAPI"]
    API --> DB[("SQLite<br/>numbered migrations")]
    API --> Queue["Analysis queue<br/>(one call at a time)"]
    Queue --> Engine["AIEngine<br/>Claude Code CLI / manual"]
    Engine -->|"JSON reply"| Check["Validate, score,<br/>fact-check (code)"]
    Check --> DB
    API --> PDF["Jinja2 template<br/>printed by Edge"]
    DB --> PDF
```

## Tests

Backend: pytest, 240 tests, covering scoring, the fact checker, reply validation, freshness dates,
duplicate detection, the analysis flow with a fake AI engine, the PDF and tracking.
Frontend: Vitest and a strict TypeScript type check.

```powershell
backend\.venv\Scripts\python -m pytest backend\tests
npm --prefix frontend test
npm --prefix frontend run typecheck
```

## Install and start

Requirements: Windows, Python 3.12 (via the `py` launcher), Node 20+, Microsoft Edge (prints
the CV PDFs in the background), and the Claude Code CLI signed in to a Claude subscription for the
analysis step. Everything installs inside the project folder; nothing global, and no browser download.

```powershell
powershell -ExecutionPolicy Bypass -File launcher\setup.ps1 -WhatIf   # show what it would do
powershell -ExecutionPolicy Bypass -File launcher\setup.ps1           # do it (safe to re-run)
```

Then double-click **Offerloop** on the desktop. The hidden launcher (`launcher/launch.pyw`)
starts the backend on a free port, waits for its health check, and opens an app window. A second
double-click only opens the window. The backend stops itself 5 minutes after the window closes, never
while an analysis is running, or straight away with **Settings → Quit Offerloop**.

## Development

```powershell
# One-time: project-local Python environment and frontend packages
py -3.12 -m venv backend\.venv
backend\.venv\Scripts\python -m pip install -r backend\requirements.txt
npm --prefix frontend install

# Live reload: backend on :8765, frontend on http://127.0.0.1:5173
powershell -ExecutionPolicy Bypass -File scripts\dev.ps1
```

To explore with invented data instead of your own:

```powershell
backend\.venv\Scripts\python scripts\load_demo.py <an empty folder>
$env:OFFERLOOP_DATA_DIR = "<that folder>"   # then start the backend as usual
```

## Known limitations

- **Windows only**, and the analysis step needs the Claude Code CLI with a subscription login
  (or the manual copy-and-paste mode).
- **The fact check can't catch everything.** It catches invented numbers, technologies, names and
  dates. It can't catch a claim made in plain words ("mentored junior developers"), a stronger verb
  ("architected" for "helped build"), or two true facts combined into a false one. Every changed
  line therefore shows its source facts, so checking takes a glance.
- **No hosted demo yet.** It's a local app; a static demo with fictional data is planned.
- The PDF template is tuned to one CV layout.
- It does not scrape jobs, fill in forms or send anything on your behalf. That's deliberate.

## Privacy

Personal data lives in `private/`, which is gitignored. Nothing in this repository is a real CV,
contact detail or application.
