"""Counting Claude calls against the daily limit.

Every attempt counts, including a retry and a call that fails, because
each one may use Pro quota. The day is the local calendar day, so the
count resets at local midnight.
"""

from __future__ import annotations

import sqlite3
from datetime import datetime, timedelta

from pydantic import BaseModel


def local_now() -> datetime:
    return datetime.now().astimezone()


class Usage(BaseModel):
    used_today: int
    limit: int
    resets_at: str  # next local midnight, ISO 8601 with offset


def calls_today(conn: sqlite3.Connection, now: datetime | None = None) -> int:
    day = (now or local_now()).date().isoformat()
    return conn.execute("SELECT COUNT(*) FROM claude_calls WHERE local_date = ?", (day,)).fetchone()[0]


def record_call(conn: sqlite3.Connection, analysis_id: int | None, attempt: int, now: datetime | None = None) -> int:
    now = now or local_now()
    cursor = conn.execute(
        "INSERT INTO claude_calls (at, local_date, analysis_id, attempt) VALUES (?, ?, ?, ?)",
        (now.isoformat(timespec="seconds"), now.date().isoformat(), analysis_id, attempt),
    )
    conn.commit()
    return int(cursor.lastrowid or 0)


def finish_call(conn: sqlite3.Connection, call_id: int, outcome: str) -> None:
    conn.execute("UPDATE claude_calls SET outcome = ? WHERE id = ?", (outcome, call_id))
    conn.commit()


def usage(conn: sqlite3.Connection, limit: int, now: datetime | None = None) -> Usage:
    now = now or local_now()
    midnight = (now + timedelta(days=1)).replace(hour=0, minute=0, second=0, microsecond=0)
    return Usage(used_today=calls_today(conn, now), limit=limit, resets_at=midnight.isoformat(timespec="seconds"))
