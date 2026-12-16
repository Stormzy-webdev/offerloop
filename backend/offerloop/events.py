"""The event log: every status change and meaningful action, timestamped.

Stats, XP, timelines and the "where am I stuck?" check (later phases) are
all calculated from these rows, so events are written from Phase 1 on.
"""

from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timezone


def record_event(conn: sqlite3.Connection, job_id: int | None, event_type: str, data: dict | None = None) -> int:
    cursor = conn.execute(
        "INSERT INTO events (job_id, type, at, data_json) VALUES (?, ?, ?, ?)",
        (job_id, event_type, datetime.now(timezone.utc).isoformat(timespec="seconds"), json.dumps(data or {})),
    )
    conn.commit()
    return int(cursor.lastrowid or 0)


def job_events(conn: sqlite3.Connection, job_id: int) -> list[dict]:
    rows = conn.execute("SELECT * FROM events WHERE job_id = ? ORDER BY id", (job_id,)).fetchall()
    return [
        {"id": r["id"], "type": r["type"], "at": r["at"], "data": json.loads(r["data_json"]), "undone_at": r["undone_at"]}
        for r in rows
    ]
