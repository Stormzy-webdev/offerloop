"""Daily copies of the database in private/backups, the last 14 kept.

SQLite's backup API copies a live database safely (a plain file copy could
catch it halfway through a write). The copy is made at start-up and checked
again every few minutes by the launched server, so one is made each day the
app is open. "Back up now" in Settings makes one on demand.
"""

from __future__ import annotations

import sqlite3
from datetime import datetime
from pathlib import Path

from pydantic import BaseModel

from .paths import DataPaths
from .usage import local_now

KEEP = 14
PREFIX = "offerloop-"


class BackupInfo(BaseModel):
    latest: str | None  # file name of the newest backup
    latest_at: str | None  # when it was made (local ISO time)
    count: int
    folder: str


def _backups(paths: DataPaths) -> list[Path]:
    # Names sort by date because the date comes first: offerloop-2026-12-17.db
    return sorted(paths.backups.glob(f"{PREFIX}*.db"))


def make_backup(paths: DataPaths, name: str | None = None) -> Path:
    paths.backups.mkdir(parents=True, exist_ok=True)
    target = paths.backups / (name or f"{PREFIX}{local_now().strftime('%Y-%m-%d_%H%M%S')}.db")
    source = sqlite3.connect(paths.db)
    copy = sqlite3.connect(target)
    try:
        source.backup(copy)
    finally:
        copy.close()
        source.close()
    _prune(paths)
    return target


def daily_backup(paths: DataPaths) -> Path | None:
    """Make today's backup if there isn't one yet. Returns the new file, or None."""
    if not paths.db.exists():
        return None
    today = local_now().strftime("%Y-%m-%d")
    if any(p.name.startswith(f"{PREFIX}{today}") for p in _backups(paths)):
        return None
    return make_backup(paths, f"{PREFIX}{today}.db")


def _prune(paths: DataPaths) -> None:
    for old in _backups(paths)[:-KEEP]:
        old.unlink(missing_ok=True)


def backup_info(paths: DataPaths) -> BackupInfo:
    files = _backups(paths)
    latest = files[-1] if files else None
    return BackupInfo(
        latest=latest.name if latest else None,
        latest_at=datetime.fromtimestamp(latest.stat().st_mtime).isoformat(timespec="minutes") if latest else None,
        count=len(files),
        folder=str(paths.backups),
    )
