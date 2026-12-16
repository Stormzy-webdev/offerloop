"""SQLite connection and the migration runner.

Migrations are plain .sql files named NNNN_description.sql in the
migrations folder. Each one runs once, in number order, and is recorded
in the schema_migrations table. This is how the database changes
without losing real data: you never edit an old file, you add a new one.
"""

from __future__ import annotations

import re
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

from .paths import MIGRATIONS_DIR

_MIGRATION_NAME = re.compile(r"^(\d{4})_[\w-]+\.sql$")


def connect(db_path: Path) -> sqlite3.Connection:
    """Open the database with the settings every connection should have."""
    # check_same_thread=False: FastAPI may use the connection from another
    # thread. Each request still opens its own connection.
    conn = sqlite3.connect(db_path, check_same_thread=False)
    conn.row_factory = sqlite3.Row  # rows behave like dicts: row["title"]
    conn.execute("PRAGMA foreign_keys = ON")
    # WAL lets the analysis worker write while the UI reads.
    conn.execute("PRAGMA journal_mode = WAL")
    return conn


def available_migrations(folder: Path = MIGRATIONS_DIR) -> list[tuple[int, Path]]:
    found = []
    for path in folder.glob("*.sql"):
        match = _MIGRATION_NAME.match(path.name)
        if not match:
            raise ValueError(f"Badly named migration file: {path.name}")
        found.append((int(match.group(1)), path))
    found.sort()
    numbers = [n for n, _ in found]
    if len(numbers) != len(set(numbers)):
        raise ValueError(f"Two migrations share a number: {numbers}")
    return found


def migrate(conn: sqlite3.Connection, folder: Path = MIGRATIONS_DIR) -> list[int]:
    """Apply any migrations that haven't run yet. Returns the numbers applied."""
    conn.execute(
        "CREATE TABLE IF NOT EXISTS schema_migrations (version INTEGER PRIMARY KEY, applied_at TEXT NOT NULL)"
    )
    done = {row[0] for row in conn.execute("SELECT version FROM schema_migrations")}
    applied = []
    for number, path in available_migrations(folder):
        if number in done:
            continue
        stamp = datetime.now(timezone.utc).isoformat(timespec="seconds")
        # executescript() runs many statements but commits anything pending
        # first. Wrapping the file in BEGIN/COMMIT ourselves makes the whole
        # migration, plus its record, succeed or fail together.
        script = (
            "BEGIN;\n"
            + path.read_text(encoding="utf-8")
            + f"\nINSERT INTO schema_migrations (version, applied_at) VALUES ({number}, '{stamp}');\nCOMMIT;"
        )
        try:
            conn.executescript(script)
        except Exception:
            conn.rollback()
            raise
        applied.append(number)
    return applied


def open_and_migrate(db_path: Path) -> sqlite3.Connection:
    conn = connect(db_path)
    migrate(conn)
    return conn
