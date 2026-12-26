# Offerloop

![CI](https://github.com/Stormzy-webdev/offerloop/actions/workflows/ci.yml/badge.svg)

A local app for my job search. I paste in a job advert and it scores how well I fit, shows what my
CV is missing for that job, and makes a tailored CV as a PDF. After I apply, it tracks the application.

I built it because tailoring a CV by hand for every job takes ages, but I don't trust an AI to do it
on its own. Left alone, it adds skills you don't have. So Claude does the rewriting, and code checks
every line against the facts in my own Master CV before anything can end up in a PDF.

It's built with Python, FastAPI, SQLite, React and TypeScript, and I used Claude Code to build it.

It's a portfolio project, made for one person on Windows. The screenshots and demo data use an invented person and invented jobs.

![One job, from opening it to marking it applied](docs/demo.gif)

*One analysed job in about 40 seconds. The fact check stops a line that says "5 interns", because the CV says 3.*

![Home screen](docs/screenshots/home.png)

![A job: score, gaps and the tailored CV with tracked changes](docs/screenshots/job.png)

*The screenshots use an invented person and made-up jobs.*

## How it works

1. Paste an advert (Ctrl+V anywhere). It's saved straight away, before any AI call, so nothing gets lost.
2. Click Analyse. One Claude call reads the advert, matches each requirement and duty to evidence in
   my Master CV, and drafts a tailored CV, a cover note and a message to the recruiter.
3. Review the CV like tracked changes in a document. For each line I can accept it, keep my original
   wording, or edit it. J, K, A and O work as keyboard shortcuts.
4. Make the PDF. It's at most two pages, and a readability check reads the PDF back the way an
   applicant tracking system would.
5. Mark it applied. Offerloop sets a follow-up reminder for a week later and keeps a copy of the CV I
   sent. There's also a pipeline board, weekly goals and a stats page.

## Decisions worth knowing about

**The AI's output gets fact-checked.** Claude has to say which facts each CV line comes from. Code then
checks the numbers, technologies, employers, titles and dates in that line against those facts. If a
line claims something the facts don't say, it's blocked until I edit it or override it, and an override
is logged. Lines I haven't reviewed go into the PDF with my original wording.

**Scores come from code, not the AI.** Claude only marks each requirement as met, partly met or
missing. The weights and thresholds are in `config/`, so the same advert gives the same score every time.

**It uses my Claude subscription, not the pay-per-token API.** The AI engine runs the Claude Code CLI
behind a small interface. Before every call it checks that I'm logged in with a subscription, and it
removes any API keys from the environment. Claude is only called when I click, one call at a time, with
a daily limit that counts retries. If I hit the limit, there's a copy-and-paste mode for the Claude app.

**Everything stays on my computer.** The backend only listens on `127.0.0.1`. My CV, database, exports
and logs live in a `private/` folder that is never committed. The tests, demo data and screenshots use
an invented person.

**Job adverts are treated as untrusted text.** If one contains something written for an AI, I'm shown
it as a warning and it isn't followed.

**The frontend only talks to the backend through one file** (`frontend/src/api/client.ts`). The AI
reply format is defined once, in a Pydantic model, and the TypeScript types are generated from it. A
test fails if the two drift apart.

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

The backend has over 300 pytest tests. They cover scoring, the fact checker, reply validation, freshness
dates, duplicate detection, the analysis flow (with a fake AI engine), the PDF and application tracking.
The frontend has a few Vitest tests and a strict TypeScript check.

```powershell
backend\.venv\Scripts\python -m pytest backend\tests
npm --prefix frontend test
npm --prefix frontend run typecheck
```

### Checking a prompt change

The prompt has changed a lot, and I wanted to know if a change actually helped. `scripts\eval_prompt.py` runs five
invented adverts through Claude and writes a small table: how many calls each needed, how many CV rules were still
broken, how many lines the fact check blocked. It tells you how many calls it will use and asks first. Run it before
and after a change, then `--compare` the two reports.

## Install and start

You need Windows, Python 3.12 (via the `py` launcher), Node 20 or newer, Microsoft Edge (it prints the
PDFs in the background), and the Claude Code CLI signed in to a Claude subscription for the analysis
step. Everything installs inside the project folder, nothing global.

```powershell
powershell -ExecutionPolicy Bypass -File launcher\setup.ps1 -WhatIf   # show what it would do
powershell -ExecutionPolicy Bypass -File launcher\setup.ps1           # do it (safe to re-run)
```

Then double-click **Offerloop** on the desktop. A hidden launcher (`launcher/launch.pyw`) starts the
backend on a free port, waits for it to be healthy, and opens an app window. Double-clicking again just
opens the window. The backend stops itself 5 minutes after the window closes, but never while an
analysis is running. **Settings → Quit Offerloop** stops it straight away.

## Development

```powershell
# One-time: a Python environment and the frontend packages, both inside the project
py -3.12 -m venv backend\.venv
backend\.venv\Scripts\python -m pip install -r backend\requirements.txt
npm --prefix frontend install

# Live reload: backend on :8765, frontend on http://127.0.0.1:5173
powershell -ExecutionPolicy Bypass -File scripts\dev.ps1
```

To try it with invented data instead of your own:

```powershell
backend\.venv\Scripts\python scripts\load_demo.py <an empty folder>
$env:OFFERLOOP_DATA_DIR = "<that folder>"   # then start the backend as usual
```

## What it can't do

- It's Windows only, and the analysis step needs the Claude Code CLI with a subscription login (or the
  copy-and-paste mode).
- The fact check misses some things. It catches invented numbers, technologies, names and dates. It
  can't catch a claim made in plain words like "mentored junior developers", a stronger verb
  ("architected" instead of "helped build"), or two true facts combined into a false one. That's why
  every changed line shows the facts it came from, so checking takes a few seconds.
- There's no hosted demo yet. It's first on [my list of what's next](docs/ROADMAP.md).
- The PDF template only fits one CV layout.
- It doesn't scrape jobs, fill in forms or send anything for me. That's on purpose.

## Privacy

My personal data lives in `private/`, which is gitignored. Nothing in this repository is a real CV,
contact detail or application.
