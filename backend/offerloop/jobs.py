"""Saved jobs: create (save-first), read, edit extracted fields, find duplicates."""

from __future__ import annotations

import json
import sqlite3
from datetime import date, datetime, timedelta, timezone

from pydantic import BaseModel

from .ai.schema import ExtractedJob
from .domain.advert_link import find_advert_link, is_web_link
from .domain.dedupe import SIMILAR_AT, overlap, same_role, shingles
from .domain.freshness import closing_date, parse_date_text, posted_date
from .domain.normalise import text_hash
from .domain.silence import silence_days

# Fields read from the advert that the user may correct by hand. Once edited,
# a field is never overwritten by a later analysis.
EDITABLE = ("company", "title", "location", "work_type", "salary", "date_posted", "closing_date",
            "contact_person", "source", "source_url")


class Job(BaseModel):
    id: int
    created_at: str
    raw_text: str
    company: str | None
    title: str | None
    location: str | None
    work_type: str | None
    salary: str | None
    date_posted: str | None
    date_posted_basis: str | None
    closing_date: str | None
    contact_person: str | None
    source: str | None
    source_url: str = ""  # link to the original advert, if the pasted text had one
    status: str
    applied_at: str | None
    follow_up_on: str | None
    user_edits: list[str]
    notes: str = ""  # private; never sent to Claude
    # The advert says silence by this date means no (agencies do this). Worked out from the text, never stored.
    silence_until: str | None = None


class Duplicate(BaseModel):
    job_id: int
    title: str | None
    company: str | None
    status: str
    reason: str


def _row_to_job(row: sqlite3.Row) -> Job:
    data = {k: row[k] for k in Job.model_fields if k not in ("user_edits", "silence_until")}
    return Job(**data, user_edits=sorted(json.loads(row["user_edits_json"])), silence_until=_silence_until(row))


def _silence_until(row: sqlite3.Row) -> str | None:
    """The last day of the agency's stated silence window, once the job is applied for."""
    if not row["applied_at"]:
        return None
    days = silence_days(row["raw_text"])
    if days is None:
        return None
    applied = datetime.fromisoformat(row["applied_at"]).astimezone().date()
    return (applied + timedelta(days=days)).isoformat()


def pasted_on(job: Job) -> date:
    """The local date the advert was pasted: relative dates count from here."""
    return datetime.fromisoformat(job.created_at).astimezone().date()


def create_job(conn: sqlite3.Connection, raw_text: str) -> Job:
    """Save the pasted text straight away, before any Claude call, so nothing is lost.

    The posting and closing dates are read from the text here, in code,
    so freshness shows the moment the job is pasted.
    """
    now = datetime.now(timezone.utc)
    today = now.astimezone().date()
    posted = posted_date(raw_text, today)
    closing = closing_date(raw_text)
    cursor = conn.execute(
        """INSERT INTO jobs (created_at, raw_text, norm_hash, date_posted, date_posted_basis, closing_date, source_url)
           VALUES (?, ?, ?, ?, ?, ?, ?)""",
        (now.isoformat(timespec="seconds"), raw_text, text_hash(raw_text),
         posted.value.isoformat() if posted else None, posted.basis if posted else None,
         closing.value.isoformat() if closing else None, find_advert_link(raw_text)),
    )
    conn.commit()
    job = get_job(conn, int(cursor.lastrowid or 0))
    assert job is not None
    return job


def get_job(conn: sqlite3.Connection, job_id: int) -> Job | None:
    row = conn.execute("SELECT * FROM jobs WHERE id = ?", (job_id,)).fetchone()
    return _row_to_job(row) if row else None


def list_jobs(conn: sqlite3.Connection) -> list[Job]:
    return [_row_to_job(r) for r in conn.execute("SELECT * FROM jobs ORDER BY id DESC").fetchall()]


def update_fields(conn: sqlite3.Connection, job_id: int, changes: dict[str, str | None]) -> Job:
    """A hand edit: saved, and remembered so analyses don't overwrite it."""
    job = get_job(conn, job_id)
    assert job is not None
    edits = set(job.user_edits)
    for field, value in changes.items():
        if field not in EDITABLE:
            raise ValueError(f"'{field}' can't be edited.")
        if field == "source_url":
            value = (value or "").strip()
            if value and not is_web_link(value):
                raise ValueError("The advert link must start with http:// or https://.")
            conn.execute("UPDATE jobs SET source_url = ? WHERE id = ?", (value, job_id))
        else:
            conn.execute(f"UPDATE jobs SET {field} = ? WHERE id = ?", (value or None, job_id))  # field is whitelisted
        edits.add(field)
    conn.execute("UPDATE jobs SET user_edits_json = ? WHERE id = ?", (json.dumps(sorted(edits)), job_id))
    conn.commit()
    return get_job(conn, job_id)  # type: ignore[return-value]


# Statuses of a job you applied for (same list as exports.AFTER_APPLYING; not imported to avoid a circular import).
APPLIED_STATUSES = ("applied", "replied", "interview", "offer", "rejected", "no_reply", "withdrawn")

NOTES_MAX = 5000


def set_notes(conn: sqlite3.Connection, job_id: int, text: str) -> Job:
    """Replace the job's private notes (trimmed). Not a hand edit of the advert, so not in user_edits."""
    text = text.strip()
    if len(text) > NOTES_MAX:
        raise ValueError(f"Notes can be at most {NOTES_MAX} characters.")
    conn.execute("UPDATE jobs SET notes = ? WHERE id = ?", (text, job_id))
    conn.commit()
    return get_job(conn, job_id)  # type: ignore[return-value]


def apply_extraction(conn: sqlite3.Connection, job: Job, extracted: ExtractedJob) -> None:
    """Fill in what Claude read from the advert, never overwriting a hand edit.

    Dates found by code at paste time win; Claude's date text is only a fallback.
    """
    values: dict[str, str | None] = {
        "company": extracted.company or None,
        "title": extracted.title or None,
        "location": extracted.location or None,
        "work_type": None if extracted.work_type == "unknown" else extracted.work_type,
        "salary": extracted.salary_text or None,
        "contact_person": extracted.contact_person or None,
        "source": None if extracted.source == "unknown" else extracted.source,
    }
    if not job.date_posted:
        found = parse_date_text(extracted.date_posted_text, pasted_on(job))
        values["date_posted"] = found.isoformat() if found else None
        if found:
            conn.execute("UPDATE jobs SET date_posted_basis = ? WHERE id = ?", (extracted.date_posted_text, job.id))
    if not job.closing_date:
        found = parse_date_text(extracted.closing_date_text, pasted_on(job))
        values["closing_date"] = found.isoformat() if found else None
    for field, value in values.items():
        if field not in job.user_edits and value is not None:
            conn.execute(f"UPDATE jobs SET {field} = ? WHERE id = ?", (value, job.id))  # field is fixed above
    conn.commit()


def delete_job(conn: sqlite3.Connection, job_id: int) -> None:
    """Delete a job you never applied for, with its analyses, scores and tailored CVs.

    Foreign keys are ON and have no cascade, so rows are deleted child-first, in one
    transaction (a failure leaves everything as it was). claude_calls rows are kept
    with analysis_id cleared: they are today's usage count, and deleting a job must
    not give back Claude calls you already used.
    """
    job = get_job(conn, job_id)
    if job is None:
        raise KeyError(job_id)
    if job.status in APPLIED_STATUSES:
        raise ValueError("Jobs you applied for stay in your history. Change the status instead.")
    analyses = "SELECT id FROM analyses WHERE job_id = ?"
    try:
        conn.execute("DELETE FROM cv_snapshots WHERE job_id = ?", (job_id,))
        conn.execute("DELETE FROM tailored_cvs WHERE job_id = ?", (job_id,))
        conn.execute(f"DELETE FROM scores WHERE analysis_id IN ({analyses})", (job_id,))
        conn.execute(f"UPDATE claude_calls SET analysis_id = NULL WHERE analysis_id IN ({analyses})", (job_id,))
        conn.execute("DELETE FROM analyses WHERE job_id = ?", (job_id,))
        conn.execute("DELETE FROM people WHERE job_id = ?", (job_id,))
        conn.execute("DELETE FROM events WHERE job_id = ?", (job_id,))
        conn.execute("DELETE FROM jobs WHERE id = ?", (job_id,))
        conn.commit()
    except Exception:
        conn.rollback()
        raise


def find_duplicates(conn: sqlite3.Connection, job: Job) -> list[Duplicate]:
    """Earlier saved jobs that look like this one. Used for a warning only."""
    found: list[Duplicate] = []
    mine = shingles(job.raw_text)
    norm_hash = conn.execute("SELECT norm_hash FROM jobs WHERE id = ?", (job.id,)).fetchone()[0]
    for row in conn.execute("SELECT * FROM jobs WHERE id != ? ORDER BY id DESC", (job.id,)).fetchall():
        other = _row_to_job(row)
        if row["norm_hash"] == norm_hash:
            reason = "Same advert text"
        elif overlap(mine, shingles(other.raw_text)) >= SIMILAR_AT:
            reason = "Almost the same advert text"
        elif same_role(job.company, job.title, other.company, other.title):
            reason = "Same company and job title"
        else:
            continue
        found.append(Duplicate(job_id=other.id, title=other.title, company=other.company, status=other.status, reason=reason))
    return found
