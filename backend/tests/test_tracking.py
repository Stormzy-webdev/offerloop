"""Statuses after applying, follow-ups and the weekly summary."""

from __future__ import annotations

import sqlite3
from datetime import datetime, timedelta, timezone

from offerloop.tracking import today

ADVERT = "Junior Developer at Example Co. Closing date: {closing}. We use Python and React."


_count = 0


def _job(client, closing: str = "2099-01-01") -> int:
    # Each job gets a different role number: an identical advert would open the job already saved.
    global _count
    _count += 1
    text = ADVERT.format(closing=closing) + f" Role number {_count}."
    return client.post("/api/jobs", json={"raw_text": text}).json()["job"]["id"]


def _mark_applied(paths, job_id: int, days_ago: int = 0, follow_up_in: int = 7) -> None:
    """Pretend Mark applied happened (that step itself is tested in test_pdf)."""
    applied = datetime.now(timezone.utc) - timedelta(days=days_ago)
    with sqlite3.connect(paths.db) as conn:
        conn.execute("UPDATE jobs SET status = 'applied', applied_at = ?, follow_up_on = ? WHERE id = ?",
                     (applied.isoformat(timespec="seconds"), (today() + timedelta(days=follow_up_in)).isoformat(), job_id))


def test_statuses_follow_the_rules(client, paths):
    job = _job(client)
    # Interview before applying makes no sense, and Applied must go through Mark applied.
    assert client.put(f"/api/jobs/{job}/status", json={"status": "interview"}).status_code == 409
    assert client.put(f"/api/jobs/{job}/status", json={"status": "applied"}).status_code == 409
    # Skipping a job, and changing your mind, both work.
    assert client.put(f"/api/jobs/{job}/status", json={"status": "skipped"}).json()["status"] == "skipped"
    assert client.put(f"/api/jobs/{job}/status", json={"status": "saved"}).json()["status"] == "saved"

    _mark_applied(paths, job)
    interview = client.put(f"/api/jobs/{job}/status", json={"status": "interview"}).json()
    assert interview["status"] == "interview" and interview["follow_up_on"] is None  # nothing to chase now
    assert client.put(f"/api/jobs/{job}/status", json={"status": "skipped"}).status_code == 409
    assert client.delete(f"/api/jobs/{job}/applied").status_code == 409  # undo only from Applied
    with sqlite3.connect(paths.db) as conn:
        assert conn.execute("SELECT COUNT(*) FROM events WHERE job_id = ? AND type = 'status'", (job,)).fetchone()[0] == 3


def test_follow_ups_show_when_due_and_can_be_done_or_snoozed(client, paths):
    due, later = _job(client), _job(client)
    _mark_applied(paths, due, days_ago=8, follow_up_in=-1)
    _mark_applied(paths, later, follow_up_in=5)

    summary = client.get("/api/summary").json()
    assert [f["job_id"] for f in summary["follow_ups"]] == [due]
    rail = {item["job"]["id"]: item for item in client.get("/api/jobs").json()}
    assert rail[due]["follow_up_due"] and not rail[later]["follow_up_due"]

    snoozed = client.post(f"/api/jobs/{due}/follow-up", json={"action": "snooze"}).json()
    assert snoozed["follow_up_on"] == (today() + timedelta(days=3)).isoformat()
    assert client.get("/api/summary").json()["follow_ups"] == []

    assert client.post(f"/api/jobs/{later}/follow-up", json={"action": "done"}).json()["follow_up_on"] is None
    assert client.post(f"/api/jobs/{later}/follow-up", json={"action": "done"}).status_code == 409


def test_summary_counts_the_week(client, paths):
    this_week, old, open_job = _job(client), _job(client), _job(client, closing=(today() + timedelta(days=2)).isoformat())
    _mark_applied(paths, this_week, days_ago=0)
    _mark_applied(paths, old, days_ago=30)
    client.put(f"/api/jobs/{old}/status", json={"status": "rejected"})

    s = client.get("/api/summary").json()
    assert s["applied_this_week"] == 1
    assert s["weekly_goal"] == 8
    assert s["to_do"] == 1 and s["closing_soon"] == 1
    assert s["applied_total"] == 2 and s["heard_back"] == 1 and s["interviews"] == 0
    rail = {item["job"]["id"]: item for item in client.get("/api/jobs").json()}
    assert rail[open_job]["closes_in_days"] == 2
    assert rail[this_week]["closes_in_days"] is None  # applied: closing no longer matters


def test_expired_and_withdrawn_are_closed_reasons(client, paths):
    """Expired: the advert closed before you applied. Withdrawn: you applied, then pulled out."""
    never_applied, applied = _job(client), _job(client)
    assert client.put(f"/api/jobs/{never_applied}/status", json={"status": "withdrawn"}).status_code == 409   # nothing to withdraw
    expired = client.put(f"/api/jobs/{never_applied}/status", json={"status": "expired"}).json()
    assert expired["status"] == "expired"
    assert client.put(f"/api/jobs/{never_applied}/status", json={"status": "saved"}).json()["status"] == "saved"  # changed your mind

    _mark_applied(paths, applied)
    assert client.put(f"/api/jobs/{applied}/status", json={"status": "expired"}).status_code == 409           # already applied
    withdrawn = client.put(f"/api/jobs/{applied}/status", json={"status": "withdrawn"}).json()
    assert withdrawn["status"] == "withdrawn" and withdrawn["follow_up_on"] is None
    summary = client.get("/api/summary").json()
    assert summary["applied_total"] == 1 and summary["heard_back"] == 0   # still an application you made; no reply
    assert client.delete(f"/api/jobs/{applied}").status_code == 422        # kept in your history
