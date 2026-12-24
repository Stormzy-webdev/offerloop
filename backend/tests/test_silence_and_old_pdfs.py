"""Agency silence windows read from the advert, and old PDFs tidied away (invented adverts)."""

import pytest

from offerloop.domain.silence import silence_days


@pytest.mark.parametrize("text, days", [
    ("If you have not had a response within two weeks, please consider the application unsuccessful.", 14),
    ("Please note: if you haven't heard from us in 10 working days your application has been unsuccessful.", 14),
    ("No response within 7 days means you were not successful on this occasion.", 7),
    ("Great role.\nIf you do not hear back from us within 14 days, consider your application unsuccessful.\nApply now", 14),
])
def test_reads_the_silence_window(text, days):
    assert silence_days(text) == days


@pytest.mark.parametrize("text", [
    "We aim to respond to every application within 5 days.",
    "The role is a 6 month contract. Unsuccessful candidates will be notified.",
    "If you have not heard from us, call the office.",
    "",
])
def test_adverts_without_one_give_none(text):
    assert silence_days(text) is None


# ---- through the app ------------------------------------------------------------------
import sqlite3
from datetime import datetime, timedelta, timezone

from offerloop.exports import archive_older_pdfs
from offerloop.tracking import today

AGENCY = ("Junior Developer at Harbourline Recruitment. Python and React. If you have not had a response within "
          "two weeks, please consider your application unsuccessful. Reference {n}.")


def _agency_job(client, paths, days_ago: int, n: int) -> int:
    job_id = client.post("/api/jobs", json={"raw_text": AGENCY.format(n=n)}).json()["job"]["id"]
    applied = datetime.now(timezone.utc) - timedelta(days=days_ago)
    with sqlite3.connect(paths.db) as conn:
        conn.execute("UPDATE jobs SET status = 'applied', applied_at = ?, follow_up_on = ? WHERE id = ?",
                     (applied.isoformat(timespec="seconds"), (today() - timedelta(days=1)).isoformat(), job_id))
    return job_id


def test_agency_job_gets_no_follow_up_and_is_suggested_for_closing_after_its_window(client, paths):
    waiting = _agency_job(client, paths, days_ago=3, n=1)
    passed = _agency_job(client, paths, days_ago=15, n=2)

    summary = client.get("/api/summary").json()
    assert summary["follow_ups"] == []                      # no follow-up message for either
    assert [s["job_id"] for s in summary["silent"]] == [passed]
    assert summary["silent"][0]["since"] == (today() - timedelta(days=1)).isoformat()

    window_end = (today() + timedelta(days=11)).isoformat()   # applied 3 days ago + 14 days
    assert client.get(f"/api/jobs/{waiting}").json()["job"]["silence_until"] == window_end
    # Nothing changed by itself: closing is the user's click.
    assert client.get(f"/api/jobs/{passed}").json()["job"]["status"] == "applied"
    assert client.put(f"/api/jobs/{passed}/status", json={"status": "no_reply"}).status_code == 200
    assert client.get("/api/summary").json()["silent"] == []


def _snapshot(conn, job_id: int, path) -> int:
    cursor = conn.execute("INSERT INTO cv_snapshots (job_id, tailored_cv_id, html, pdf_path, cut_items_json, created_at) "
                          "VALUES (?, NULL, '', ?, '[]', 'now')", (job_id, str(path)))
    return int(cursor.lastrowid)


def test_older_pdfs_move_to_old_and_snapshots_still_point_at_them(client, paths):
    job_id = client.post("/api/jobs", json={"raw_text": "Junior Developer at Example Co. Python. Reference 9."}).json()["job"]["id"]
    paths.exports.mkdir(parents=True, exist_ok=True)
    older, newest = paths.exports / "Thandi_CV_Dev_Hybrid.pdf", paths.exports / "Thandi_CV_Dev.pdf"
    other_job_file = paths.exports / "Other_CV.pdf"
    for f in (older, newest, other_job_file):
        f.write_bytes(b"%PDF-1.4 fake")
    with sqlite3.connect(paths.db) as conn:
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = OFF")
        old_id = _snapshot(conn, job_id, older)
        new_id = _snapshot(conn, job_id, newest)
        assert archive_older_pdfs(conn, job_id, new_id, paths) == 1
        stored = conn.execute("SELECT pdf_path FROM cv_snapshots WHERE id = ?", (old_id,)).fetchone()["pdf_path"]

    assert not older.exists() and newest.exists() and other_job_file.exists()
    assert stored == str(paths.exports / "old" / older.name) and (paths.exports / "old" / older.name).is_file()
    with sqlite3.connect(paths.db) as conn:
        conn.row_factory = sqlite3.Row
        assert archive_older_pdfs(conn, job_id, new_id, paths) == 0   # nothing left to move
