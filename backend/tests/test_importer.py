"""Importing the old job-agent app's jobs (with a fictional old database)."""

from __future__ import annotations

import sqlite3

from offerloop.db import open_and_migrate
from offerloop.importer import import_old_jobs

OLD_SCHEMA = """
CREATE TABLE jobs (
    id INTEGER PRIMARY KEY AUTOINCREMENT, source TEXT NOT NULL, external_id TEXT NOT NULL, url TEXT,
    title TEXT, company TEXT, location TEXT, description TEXT, posted_at TEXT, score INTEGER,
    fit_summary TEXT, missing TEXT, red_flags TEXT, cover_letter TEXT, cv_highlights TEXT,
    status TEXT NOT NULL DEFAULT 'new', notes TEXT, created_at TEXT, updated_at TEXT, applied_at TEXT,
    stage TEXT, stage_updated_at TEXT, follow_up_on TEXT, applied_via TEXT, followups INTEGER DEFAULT 0,
    cv_path TEXT, cv_changes TEXT, UNIQUE(source, external_id))
"""

OLD_ROWS = [
    # source, external_id, url, title, company, description, posted_at, status, created_at, applied_at, stage, follow_up_on
    ("manual", "a1", "https://www.linkedin.com/jobs/view/1", "Junior Developer", "Example Co",
     "Junior Developer at Example Co. Python and React.", "2026-11-10T00:00:00+00:00", "applied",
     "2026-11-12T08:00:00+00:00", "2026-11-13T09:30:00+00:00", "applied", "2026-11-20"),
    ("manual", "a2", "https://www.pnet.co.za/jobs/2", "Data Analyst", "Sample Ltd",
     "Data Analyst at Sample Ltd. SQL.", None, "approved", "2026-11-12T08:00:00+00:00", None, None, None),
    ("logged", "a3", "https://example.org/3", "Support Engineer", None, None, None, "rejected",
     "2026-11-14T08:00:00", None, None, None),
]


def _old_db(tmp_path):
    path = tmp_path / "old-jobs.db"
    with sqlite3.connect(path) as old:
        old.execute(OLD_SCHEMA)
        old.executemany(
            """INSERT INTO jobs (source, external_id, url, title, company, description, posted_at, status,
                                 created_at, applied_at, stage, follow_up_on) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)""",
            OLD_ROWS,
        )
    return path


def test_old_jobs_come_across_with_their_status(tmp_path, paths):
    old = _old_db(tmp_path)
    before = old.read_bytes()
    conn = open_and_migrate(paths.db)
    result = import_old_jobs(conn, old)
    assert result.imported == 3 and result.by_status == {"applied": 1, "saved": 1, "skipped": 1}

    jobs = {row["title"]: row for row in conn.execute("SELECT * FROM jobs")}
    applied = jobs["Junior Developer"]
    assert applied["status"] == "applied"
    assert applied["applied_at"] == "2026-11-13T09:30:00+00:00" and applied["follow_up_on"] == "2026-11-20"
    assert applied["date_posted"] == "2026-11-10" and applied["source"] == "linkedin"
    assert "Link: https://www.linkedin.com/jobs/view/1" in applied["raw_text"]
    assert jobs["Data Analyst"]["status"] == "saved" and jobs["Data Analyst"]["source"] == "pnet"
    # No description: the advert text is made from the title and link, and it's "Not applying".
    support = jobs["Support Engineer"]
    assert support["status"] == "skipped" and support["raw_text"].startswith("Support Engineer at unknown company")

    # Running it again changes nothing, and the old database was never written to.
    again = import_old_jobs(conn, old)
    assert again.imported == 0 and again.skipped_already_imported == 3
    assert conn.execute("SELECT COUNT(*) FROM jobs").fetchone()[0] == 3
    assert old.read_bytes() == before
    conn.close()
