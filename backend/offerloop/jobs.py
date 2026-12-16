"""Saved jobs. Step 1c needs only create and read; 1d adds duplicates and freshness."""

from __future__ import annotations

import sqlite3
from datetime import datetime, timezone

from pydantic import BaseModel

from .domain.normalise import text_hash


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
    closing_date: str | None
    contact_person: str | None
    source: str | None
    status: str
    applied_at: str | None
    follow_up_on: str | None


def create_job(conn: sqlite3.Connection, raw_text: str) -> Job:
    """Save the pasted text straight away, before any Claude call, so nothing is lost."""
    cursor = conn.execute(
        "INSERT INTO jobs (created_at, raw_text, norm_hash) VALUES (?, ?, ?)",
        (datetime.now(timezone.utc).isoformat(timespec="seconds"), raw_text, text_hash(raw_text)),
    )
    conn.commit()
    job = get_job(conn, int(cursor.lastrowid or 0))
    assert job is not None
    return job


def get_job(conn: sqlite3.Connection, job_id: int) -> Job | None:
    row = conn.execute("SELECT * FROM jobs WHERE id = ?", (job_id,)).fetchone()
    return Job(**{k: row[k] for k in Job.model_fields}) if row else None


def list_jobs(conn: sqlite3.Connection) -> list[Job]:
    rows = conn.execute("SELECT * FROM jobs ORDER BY id DESC").fetchall()
    return [Job(**{k: r[k] for k in Job.model_fields}) for r in rows]
