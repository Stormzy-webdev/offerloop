# Offerloop

A local app for a job search: paste a job advert, get a match score and a fact-checked,
tailored CV as a PDF, then track the application.

> Work in progress (Phase 1). A full README with screenshots, architecture and design
> decisions comes in Phase 5.

## Install and start

Requirements: Windows, Python 3.12 (via the `py` launcher), Node 20+, Microsoft Edge (prints
the CV PDFs in the background). Everything installs inside the project folder; nothing global,
and no browser download.

```powershell
powershell -ExecutionPolicy Bypass -File launcher\setup.ps1 -WhatIf   # show what it would do
powershell -ExecutionPolicy Bypass -File launcher\setup.ps1           # do it (safe to re-run)
```

Then double-click **Offerloop** on the desktop. The hidden launcher (`launcher/launch.pyw`,
run by `pythonw.exe`, so no console) starts the backend on a free port (8770 if it can), waits
for its health check, and opens an app window in Brave, Edge or Chrome (the default browser if
none is found). A second double-click only opens the window. The backend stops itself 5 minutes
after the window closes, never while an analysis is running, or straight away with **Settings →
Quit Offerloop**. **Start with Windows** in Settings adds a shortcut to the Startup folder.
Logs: `private/logs/launcher.log` and `backend.log` (rotated).

## Development

Requirements: as above.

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
