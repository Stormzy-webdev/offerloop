"""Daily database backups (kept in the test's own temporary data folder)."""

from __future__ import annotations

import sqlite3

from offerloop.backup import KEEP, daily_backup, make_backup


def test_start_up_makes_todays_backup_once(client, paths):
    info = client.get("/api/backups").json()
    assert info["count"] == 1 and info["latest"].startswith("offerloop-")
    assert daily_backup(paths) is None  # already made today
    # The copy is a real, readable database.
    with sqlite3.connect(paths.backups / info["latest"]) as conn:
        assert conn.execute("SELECT COUNT(*) FROM jobs").fetchone()[0] == 0


def test_back_up_now_and_only_the_newest_are_kept(client, paths):
    assert client.post("/api/backups").json()["count"] == 2
    for n in range(KEEP + 3):
        make_backup(paths, f"offerloop-2000-01-{n + 1:02d}.db")
    assert len(list(paths.backups.glob("offerloop-*.db"))) == KEEP


# ---- restore -----------------------------------------------------------------------
import pytest
from offerloop.backup import RestoreError, list_backups, restore


def _add_job(client, text):
    return client.post("/api/jobs", json={"raw_text": text}).json()["job"]["id"]


def _jobs(client):
    return [j["job"]["id"] for j in client.get("/api/jobs").json()]


def test_restore_brings_back_a_deleted_job_and_keeps_a_safety_copy(client, paths):
    keep = _add_job(client, "Junior Developer at Fictional Co. We use Python. Role 1.")
    gone = _add_job(client, "Data Analyst at Invented Ltd. We use SQL. Role 2.")
    name = make_backup(paths, "offerloop-2000-01-01.db").name
    assert client.delete(f"/api/jobs/{gone}").status_code == 200
    assert _jobs(client) == [keep]

    rows = client.get("/api/backups/list").json()
    assert any(r["name"] == name and r["jobs"] == 2 for r in rows)

    response = client.post(f"/api/backups/{name}/restore", json={"confirm": "restore"})
    assert response.status_code == 200
    assert sorted(_jobs(client)) == sorted([keep, gone])
    # What was there before is kept, and shows up in the list.
    safety = response.json()["safety_copy"]
    assert safety.startswith("before-restore-") and (paths.backups / safety).is_file()
    with sqlite3.connect(paths.backups / safety) as conn:
        assert conn.execute("SELECT COUNT(*) FROM jobs").fetchone()[0] == 1
    assert safety in [r["name"] for r in client.get("/api/backups/list").json()]


def test_restore_needs_the_confirmation_word(client, paths):
    name = make_backup(paths, "offerloop-2000-01-01.db").name
    assert client.post(f"/api/backups/{name}/restore", json={"confirm": "yes"}).status_code == 422


@pytest.mark.parametrize("bad", ["..\\x.db", "../x.db", "offerloop-2000-01-01.db.bak", "nothing.db", "offerloop-2099-01-01.db"])
def test_restore_refuses_bad_names(client, paths, bad):
    with pytest.raises(RestoreError):
        restore(paths, bad)


def test_restore_refuses_a_file_that_is_not_an_offerloop_database(client, paths):
    other = paths.backups / "offerloop-2000-02-02.db"
    with sqlite3.connect(other) as conn:
        conn.execute("CREATE TABLE notes (x)")
    with pytest.raises(RestoreError):
        restore(paths, other.name)
    junk = paths.backups / "offerloop-2000-03-03.db"
    junk.write_bytes(b"not a database at all")
    with pytest.raises(RestoreError):
        restore(paths, junk.name)


def test_restore_is_refused_while_claude_is_working(client, paths, monkeypatch):
    name = make_backup(paths, "offerloop-2000-01-01.db").name
    monkeypatch.setattr(type(client.app.state.worker), "busy", property(lambda self: True))
    assert client.post(f"/api/backups/{name}/restore", json={"confirm": "restore"}).status_code == 409


def test_an_older_backup_is_migrated_after_restoring(client, paths):
    name = make_backup(paths, "offerloop-2000-01-01.db").name
    old = paths.backups / name
    with sqlite3.connect(old) as conn:
        conn.execute("DELETE FROM schema_migrations WHERE version = 6")
        conn.execute("ALTER TABLE jobs DROP COLUMN source_url")
    assert client.post(f"/api/backups/{name}/restore", json={"confirm": "restore"}).status_code == 200
    job = _add_job(client, "Tester at Fictional Co. Role 3.")
    assert client.get(f"/api/jobs/{job}").json()["job"]["source_url"] == ""
