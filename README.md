# Offerloop

A local app for a job search: paste a job advert, get a match score and a fact-checked,
tailored CV as a PDF, then track the application.

> Work in progress (Phase 1). A full README with screenshots, architecture and design
> decisions comes in Phase 5.

## Development

Requirements: Windows, Python 3.12 (via the `py` launcher), Node 20+.

```powershell
# One-time: project-local Python environment and frontend packages
py -3.12 -m venv backend\.venv
backend\.venv\Scripts\python -m pip install -r backend\requirements.txt
npm --prefix frontend install

# Live reload: backend on :8765, frontend on http://127.0.0.1:5173
powershell -ExecutionPolicy Bypass -File scripts\dev.ps1
```

Tests and type checks:

```powershell
backend\.venv\Scripts\python -m pytest backend\tests
npm --prefix frontend run typecheck
```

Personal data (CVs, database, exports, logs) lives in `private/`, which is never committed.
