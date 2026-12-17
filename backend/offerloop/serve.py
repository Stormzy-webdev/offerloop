"""The backend as the desktop launcher runs it (no console, no live reload).

    backend\\.venv\\Scripts\\pythonw.exe -m offerloop.serve      (run from backend/)

What it does on top of plain uvicorn:
- picks a free port (8770 if it can) and binds to 127.0.0.1 only;
- once the server is up, writes run.json (port, pid, token) so the launcher
  can find this copy and check it really is Offerloop;
- shuts down when the window has been closed for a few minutes (no
  heartbeats) and no analysis is running, or when Quit is pressed;
- logs to private/logs/backend.log, rotated, because pythonw has no console.
"""

from __future__ import annotations

import json
import logging
import os
import socket
import threading
import time
from logging.handlers import RotatingFileHandler

import uvicorn

from .backup import daily_backup
from .paths import data_paths

HOST = "127.0.0.1"
PREFERRED_PORT = 8770  # dev mode uses 8765, so both can run side by side
CHECK_EVERY_SECONDS = 15

log = logging.getLogger("offerloop.serve")


def pick_port(preferred: int = PREFERRED_PORT) -> int:
    """The preferred port if it's free, otherwise any free port Windows gives us."""
    for port in (preferred, 0):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
            try:
                probe.bind((HOST, port))
            except OSError:
                continue
            return probe.getsockname()[1]
    raise OSError("No free port found")


def setup_logging(log_dir) -> None:
    log_dir.mkdir(parents=True, exist_ok=True)
    handler = RotatingFileHandler(log_dir / "backend.log", maxBytes=1_000_000, backupCount=3, encoding="utf-8")
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s"))
    root = logging.getLogger()
    root.setLevel(logging.INFO)
    root.addHandler(handler)


def main() -> None:
    paths = data_paths()
    setup_logging(paths.logs)
    try:
        run(paths)
    except Exception:
        log.exception("Backend stopped with an error")
        raise


def run(paths) -> None:
    # Imported here so logging is set up before the app logs anything.
    from .main import INSTANCE_TOKEN, app

    port = pick_port()
    config = uvicorn.Config(app, host=HOST, port=port, log_config=None, access_log=False)
    server = uvicorn.Server(config)
    lifecycle = app.state.lifecycle
    lifecycle.on_quit = lambda: setattr(server, "should_exit", True)

    def watch() -> None:
        # Wait until uvicorn is really listening before telling the launcher.
        while not server.started:
            if server.should_exit:
                return
            time.sleep(0.1)
        paths.run_file.write_text(json.dumps({"port": port, "pid": os.getpid(), "token": INSTANCE_TOKEN}), encoding="utf-8")
        log.info("Offerloop running on http://%s:%s (pid %s)", HOST, port, os.getpid())
        while not server.should_exit:
            time.sleep(CHECK_EVERY_SECONDS)
            try:
                daily_backup(paths)  # a new day while the app stays open
            except Exception:
                log.exception("Daily backup failed")
            # app.state.worker exists once the app has started (see main.lifespan).
            if lifecycle.should_shut_down(busy=app.state.worker.busy):
                log.info("No window for %.0f s and nothing running: shutting down", lifecycle.idle_seconds())
                server.should_exit = True

    threading.Thread(target=watch, name="idle-watch", daemon=True).start()
    try:
        server.run()
    finally:
        _remove_run_file(paths)
        log.info("Offerloop stopped")


def _remove_run_file(paths) -> None:
    """Delete run.json, but only if it is still ours (another copy may have replaced it)."""
    try:
        if json.loads(paths.run_file.read_text(encoding="utf-8")).get("pid") == os.getpid():
            paths.run_file.unlink()
    except (OSError, ValueError):
        pass


if __name__ == "__main__":
    main()
