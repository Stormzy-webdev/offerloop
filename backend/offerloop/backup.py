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

from .db import open_and_migrate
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


# ---- restore ------------------------------------------------------------------------
SAFETY_PREFIX = "before-restore-"
_REQUIRED_TABLES = {"schema_migrations", "jobs", "fact_versions"}


class BackupRow(BaseModel):
    name: str
    made_at: str  # local ISO time
    size_kb: int
    jobs: int | None  # None when the file can't be read


class RestoreError(Exception):
    """Shown to the user as is, so keep the wording plain."""


def _open_read_only(path: Path) -> sqlite3.Connection:
    return sqlite3.connect(f"{path.resolve().as_uri()}?mode=ro", uri=True)


def _job_count(path: Path) -> int | None:
    try:
        conn = _open_read_only(path)
        try:
            return int(conn.execute("SELECT COUNT(*) FROM jobs").fetchone()[0])
        finally:
            conn.close()
    except sqlite3.Error:
        return None


def list_backups(paths: DataPaths) -> list[BackupRow]:
    """Newest first: name, when, size and how many jobs each copy holds."""
    rows = []
    # Safety copies are listed too, so a restore can be undone.
    files = sorted(list(paths.backups.glob(f"{PREFIX}*.db")) + list(paths.backups.glob(f"{SAFETY_PREFIX}*.db")),
                   key=lambda f: f.stat().st_mtime)
    for file in reversed(files):
        stat = file.stat()
        rows.append(BackupRow(
            name=file.name,
            made_at=datetime.fromtimestamp(stat.st_mtime).isoformat(timespec="minutes"),
            size_kb=max(1, round(stat.st_size / 1024)),
            jobs=_job_count(file),
        ))
    return rows


def _backup_file(paths: DataPaths, name: str) -> Path:
    """The backup with this name. Only a plain file name inside the backups folder is accepted."""
    candidate = paths.backups / name
    plain = name == Path(name).name and "/" not in name and "\\" not in name
    if not plain or not name.startswith((PREFIX, SAFETY_PREFIX)) or not name.endswith(".db") or not candidate.is_file():
        raise RestoreError("That backup doesn't exist.")
    return candidate


def restore(paths: DataPaths, name: str) -> Path:
    """Replace the live database with a backup. Returns the safety copy of what was there.

    The current database is copied first, so a restore can itself be undone.
    The caller must make sure nothing is writing (no analysis running).
    """
    source_file = _backup_file(paths, name)
    # It must be an Offerloop database, not just any SQLite file.
    try:
        check = _open_read_only(source_file)
        try:
            tables = {row[0] for row in check.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}
        finally:
            check.close()
    except sqlite3.Error as error:
        raise RestoreError("That file isn't a readable database.") from error
    if not _REQUIRED_TABLES <= tables:
        raise RestoreError("That file isn't an Offerloop backup.")

    safety = make_backup(paths, f"{SAFETY_PREFIX}{local_now().strftime('%Y-%m-%d_%H%M%S')}.db")
    source = _open_read_only(source_file)
    live = sqlite3.connect(paths.db)
    try:
        source.backup(live)
    finally:
        live.close()
        source.close()
    open_and_migrate(paths.db).close()  # an older backup gets the newer tables
    return safety
