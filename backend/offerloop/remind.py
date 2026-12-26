"""What the daily scheduled task runs: `pythonw -m offerloop.remind --data <folder>`.

It reads the database, shows at most one notification and exits. It never starts the
backend, never calls Claude and never runs migrations. pythonw has no console, so it
writes to logs/reminder.log.
"""

from __future__ import annotations

import argparse
import logging
import sys
from logging.handlers import RotatingFileHandler
from pathlib import Path

from .paths import DataPaths, data_paths
from .reminders import APP_ID, show_toast, todays_message


def _log(paths: DataPaths) -> logging.Logger:
    paths.logs.mkdir(parents=True, exist_ok=True)
    handler = RotatingFileHandler(paths.logs / "reminder.log", maxBytes=100_000, backupCount=1, encoding="utf-8")
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
    log = logging.getLogger("offerloop.remind")
    log.setLevel(logging.INFO)
    log.handlers = [handler]
    return log


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="offerloop.remind")
    parser.add_argument("--data", type=Path, help="the data folder (private/ if left out)")
    parser.add_argument("--app-id", default=APP_ID)
    args = parser.parse_args(argv)
    paths = DataPaths(args.data) if args.data else data_paths()

    try:
        text = todays_message(paths)
        if text is None:
            return 0   # nothing to say, so say nothing
        show_toast(text, app_id=args.app_id)
        _log(paths).info("Notification shown: %s", text)
        return 0
    except Exception:
        # The exit code shows in Task Scheduler as "Last Run Result".
        _log(paths).exception("Daily reminder failed")
        return 1


if __name__ == "__main__":
    sys.exit(main())
