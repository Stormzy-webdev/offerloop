"""One-off import of saved jobs from the old job-agent app (Documents\\job-agent).

The old database is opened read-only: nothing in it is changed. Each old job
becomes an Offerloop job with its advert text, title, company, posting date
and, if it was applied for, the applied and follow-up dates.

Status mapping (the old app had a review step, then an application stage):
    old status "applied" (or stage "applied") -> applied
    old status "approved" (you meant to apply)  -> saved   ("To do")
    old status "rejected" (you passed on it)    -> skipped ("Not applying"; can be undone)
    anything else                               -> saved

Not imported: the old scores (worked out differently, so they'd mislead next
to Offerloop's), cover letters and CV highlights. Analyse a job to get a new
score and tailored CV.

Running it twice is safe: each imported job records the old id in an
"imported" event, and jobs already imported are skipped.
"""

from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

from pydantic import BaseModel

from .domain.normalise import text_hash
from .events import record_event

STATUS_MAP = {"applied": "applied", "approved": "saved", "rejected": "skipped"}


class ImportResult(BaseModel):
    imported: int
    skipped_already_imported: int
    by_status: dict[str, int]


def _source(url: str) -> str:
    url = (url or "").lower()
    if "linkedin." in url:
        return "linkedin"
    if "pnet." in url:
        return "pnet"
    return "unknown"


def _utc(value: str | None) -> str | None:
    """Old timestamps as UTC ISO text, the way Offerloop stores them."""
    if not value:
        return None
    moment = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=timezone.utc)
    return moment.astimezone(timezone.utc).isoformat(timespec="seconds")


def _advert_text(row: sqlite3.Row) -> str:
    """The old advert text, with the job link kept at the end (Offerloop has no link field)."""
    parts = [row["description"] or f"{row['title'] or 'Untitled job'} at {row['company'] or 'unknown company'}"]
    if row["url"] and row["url"] not in parts[0]:
        parts.append(f"Link: {row['url']}")
    return "\n\n".join(parts)


def already_imported(conn: sqlite3.Connection) -> set[int]:
    rows = conn.execute("SELECT data_json FROM events WHERE type = 'imported'").fetchall()
    return {json.loads(row["data_json"]).get("old_id") for row in rows}


def import_old_jobs(conn: sqlite3.Connection, old_db: Path) -> ImportResult:
    old = sqlite3.connect(f"file:{old_db.as_posix()}?mode=ro", uri=True)  # read-only
    old.row_factory = sqlite3.Row
    try:
        rows = old.execute("SELECT * FROM jobs ORDER BY id").fetchall()
    finally:
        old.close()

    done = already_imported(conn)
    imported, skipped = 0, 0
    by_status: dict[str, int] = {}
    for row in rows:
        if row["id"] in done:
            skipped += 1
            continue
        applied = row["status"] == "applied" or row["stage"] == "applied"
        status = "applied" if applied else STATUS_MAP.get(row["status"], "saved")
        raw_text = _advert_text(row)
        # Title and company count as hand edits, so a later analysis won't replace them.
        edits = [field for field in ("title", "company") if row[field]]
        cursor = conn.execute(
            """INSERT INTO jobs (created_at, raw_text, norm_hash, company, title, date_posted, date_posted_basis,
                                 source, status, applied_at, follow_up_on, user_edits_json)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                _utc(row["created_at"]) or datetime.now(timezone.utc).isoformat(timespec="seconds"),
                raw_text,
                text_hash(raw_text),
                row["company"],
                row["title"],
                row["posted_at"][:10] if row["posted_at"] else None,
                "from the old app" if row["posted_at"] else None,
                _source(row["url"]),
                status,
                _utc(row["applied_at"]) if applied else None,
                row["follow_up_on"][:10] if applied and row["follow_up_on"] else None,
                json.dumps(edits),
            ),
        )
        record_event(conn, int(cursor.lastrowid or 0), "imported",
                     {"from": "job-agent", "old_id": row["id"], "old_status": row["status"], "old_stage": row["stage"]})
        imported += 1
        by_status[status] = by_status.get(status, 0) + 1
    conn.commit()
    return ImportResult(imported=imported, skipped_already_imported=skipped, by_status=by_status)
