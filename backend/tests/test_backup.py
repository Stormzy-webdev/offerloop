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
