"""FastAPI app: the API under /api, plus the built frontend at /.

Run for development with:
    backend\\.venv\\Scripts\\python -m uvicorn offerloop.main:app --app-dir backend --reload
(scripts/dev.ps1 does this for you.)
"""

from __future__ import annotations

import logging
import os
import secrets
from collections.abc import Callable
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse

from . import APP_NAME, __version__
from .ai.claude_code import ClaudeCodeEngine
from .ai.engine import AIEngine
from .api import answers as answers_api
from .api import cv as cv_api
from .api import exports as exports_api
from .api import insights as insights_api
from .api import jobs as jobs_api
from .api import people as people_api
from .api import settings as settings_api
from .api import system as system_api
from .api import tracking as tracking_api
from .backup import daily_backup
from .db import open_and_migrate
from .guard import add_local_only_guard
from .lifecycle import Lifecycle
from .paths import FRONTEND_DIST, DataPaths, data_paths
from .reminders import DailyReminder
from .startup import StartupShortcut
from .worker import AnalysisWorker

# A random token made once per process. The launcher reads it from run.json
# and compares it with /api/health, to be sure the program on that port is
# really this copy of Offerloop and not something else. The launcher makes the
# token itself and passes it in OFFERLOOP_TOKEN, so it can recognise the backend
# it started (the venv's pythonw.exe starts Python as a child process, so the
# process ID the launcher sees isn't the one that writes run.json).
INSTANCE_TOKEN = os.environ.get("OFFERLOOP_TOKEN") or secrets.token_hex(16)


def create_app(
    paths: DataPaths | None = None,
    engine_factory: Callable[[], AIEngine] | None = None,
    startup: StartupShortcut | None = None,
    reminder: DailyReminder | None = None,
) -> FastAPI:
    """Build the app. Tests pass their own data folder, a fake engine and a temporary Startup folder."""
    paths = paths or data_paths()
    data = paths  # a non-optional name for the closures below

    def default_engine() -> AIEngine:
        return ClaudeCodeEngine(workdir=data.claude_workdir)

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        paths.ensure()
        # Bring the database up to date before serving any request.
        open_and_migrate(paths.db).close()
        # Today's backup, if there isn't one yet. A failed backup must not stop the app.
        try:
            daily_backup(paths)
        except Exception:
            logging.getLogger(__name__).exception("Daily backup failed")
        # The worker runs queued analyses in a background thread.
        app.state.worker = AnalysisWorker(paths.db, engine_factory or default_engine)
        app.state.worker.start()
        yield
        app.state.worker.stop()

    app = FastAPI(title="Offerloop", version=__version__, lifespan=lifespan)
    app.state.paths = paths
    app.state.lifecycle = Lifecycle()  # heartbeat + quit; serve.py wires up the shutdown
    app.state.startup = startup or StartupShortcut()
    app.state.reminder = reminder or DailyReminder(paths)
    add_local_only_guard(app)   # refuse requests that come from other websites

    @app.get("/api/health")
    def health() -> dict:
        return {"app": APP_NAME, "version": __version__, "pid": os.getpid(), "token": INSTANCE_TOKEN}

    app.include_router(cv_api.router)
    app.include_router(jobs_api.router)
    app.include_router(settings_api.router)
    app.include_router(exports_api.router)
    app.include_router(system_api.router)
    app.include_router(tracking_api.router)
    app.include_router(answers_api.router)
    app.include_router(people_api.router)
    app.include_router(insights_api.router)

    # Must be last: it catches every path the routes above don't.
    _mount_frontend(app)
    return app


def _mount_frontend(app: FastAPI) -> None:
    """Serve the built React app, so everything runs on one port.

    Any path that isn't an API route or a real file gets index.html, so
    links like /jobs/12 work after a page reload (the React router handles them).
    """
    index = FRONTEND_DIST / "index.html"

    @app.get("/{path:path}", include_in_schema=False)
    def frontend(path: str):
        if path.startswith("api/"):
            # Unknown API path: a JSON 404, not the HTML page.
            raise HTTPException(status_code=404, detail="Not found")
        candidate = (FRONTEND_DIST / path).resolve()
        # Only serve files that are really inside dist (blocks ../ tricks).
        if path and candidate.is_file() and FRONTEND_DIST.resolve() in candidate.parents:
            return FileResponse(candidate)
        if index.is_file():
            return FileResponse(index)
        return {"message": "Frontend not built yet. Run: npm --prefix frontend run build"}


app = create_app()
