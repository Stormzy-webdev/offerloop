"""The 3-minute test: your own time from paste to sent, worked out from timestamps (invented ones)."""

from __future__ import annotations

import sqlite3
from datetime import datetime, timedelta, timezone

from offerloop.tracking import attention_seconds, attention_times

T0 = datetime(2026, 12, 1, 9, 0, 0, tzinfo=timezone.utc)
IDLE = timedelta(minutes=10)


def at(seconds: int) -> datetime:
    return T0 + timedelta(seconds=seconds)


def test_a_normal_flow_counts_everything_except_claude():
    # Pasted, Claude works for 60s, then 100s of review before Mark applied.
    claude = [(at(5), at(65))]
    points = [at(5), at(65), at(70), at(165)]
    assert attention_seconds(T0, at(165), points, claude, IDLE) == 165 - 60


def test_a_long_idle_gap_is_not_counted():
    # Walked away for 30 minutes between two actions.
    points = [at(20), at(20 + 1800), at(20 + 1800 + 40)]
    assert attention_seconds(T0, at(20 + 1800 + 40), points, [], IDLE) == 20 + 40


def test_a_gap_just_under_the_limit_is_counted():
    assert attention_seconds(T0, at(590), [], [], IDLE) == 590


def test_a_re_analysis_removes_both_claude_runs():
    claude = [(at(2), at(52)), (at(100), at(160))]
    points = [at(2), at(52), at(100), at(160)]
    assert attention_seconds(T0, at(200), points, claude, IDLE) == 200 - 50 - 60


def test_claude_time_outside_the_window_is_ignored():
    claude = [(at(-500), at(-400)), (at(900), at(960))]   # before the paste and after applying
    assert attention_seconds(T0, at(120), [], claude, IDLE) == 120


# ---- from the database ------------------------------------------------------------------------
def _insert_job(conn, created: datetime) -> int:
    cursor = conn.execute("INSERT INTO jobs (created_at, raw_text, norm_hash) VALUES (?, 'x', ?)",
                          (created.isoformat(timespec="seconds"), f"h{created.timestamp()}"))
    return int(cursor.lastrowid)


def _event(conn, job, kind, when, undone=None):
    conn.execute("INSERT INTO events (job_id, type, at, undone_at) VALUES (?, ?, ?, ?)",
                 (job, kind, when.isoformat(timespec="seconds"), undone.isoformat(timespec="seconds") if undone else None))


def test_attention_times_uses_the_last_applied_event_and_skips_undone_and_imported(paths, client):
    with sqlite3.connect(paths.db) as conn:
        conn.row_factory = sqlite3.Row
        done = _insert_job(conn, T0)
        _event(conn, done, "applied", at(100))
        undone = _insert_job(conn, T0 + timedelta(days=1))
        _event(conn, undone, "applied", T0 + timedelta(days=1, seconds=50), undone=T0 + timedelta(days=1, seconds=90))
        imported = _insert_job(conn, T0 + timedelta(days=2))
        _event(conn, imported, "imported", T0 + timedelta(days=2))
        _event(conn, imported, "applied", T0 + timedelta(days=2, seconds=10))
        reapplied = _insert_job(conn, T0 + timedelta(days=3))
        _event(conn, reapplied, "applied", T0 + timedelta(days=3, seconds=30), undone=T0 + timedelta(days=3, seconds=40))
        _event(conn, reapplied, "applied", T0 + timedelta(days=3, seconds=200))
        conn.execute("INSERT INTO analyses (job_id, cache_key, prompt_version, schema_version, fact_version_id, engine, model, status, queued_at, started_at, finished_at)"
                     " VALUES (?, 'k', 1, 1, 1, 'fake', 'm', 'done', ?, ?, ?)",
                     (reapplied, (T0 + timedelta(days=3)).isoformat(), (T0 + timedelta(days=3, seconds=10)).isoformat(),
                      (T0 + timedelta(days=3, seconds=70)).isoformat()))
        conn.commit()
        assert sorted(attention_times(conn)) == [100, 200 - 60]


def test_stats_hide_the_time_until_enough_jobs_are_measured(client, paths):
    stats = client.get("/api/insights/stats").json()
    assert stats["median_attention_seconds"] is None
    assert stats["attention_jobs_needed"] == 5 and stats["jobs_measured"] == 0
    with sqlite3.connect(paths.db) as conn:
        for n, seconds in enumerate([100, 150, 170, 200, 400]):
            job = _insert_job(conn, T0 + timedelta(days=n))
            _event(conn, job, "applied", T0 + timedelta(days=n, seconds=seconds))
        conn.commit()
    stats = client.get("/api/insights/stats").json()
    assert stats["jobs_measured"] == 5 and stats["median_attention_seconds"] == 170
    assert stats["under_target"] == 3 and stats["attention_target_seconds"] == 180
