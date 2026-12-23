import sqlite3

import pytest

from offerloop.db import connect, migrate


def tables(conn: sqlite3.Connection) -> set[str]:
    return {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}


def test_migrations_create_phase1_tables(tmp_path):
    conn = connect(tmp_path / "t.db")
    assert migrate(conn) == [1, 2, 3, 4, 5, 6]
    assert {"jobs", "analyses", "fact_versions", "tailored_cvs", "events", "settings", "claude_calls"} <= tables(conn)


def test_migrations_run_only_once(tmp_path):
    conn = connect(tmp_path / "t.db")
    migrate(conn)
    assert migrate(conn) == []


def test_new_migration_keeps_existing_data(tmp_path):
    folder = tmp_path / "migrations"
    folder.mkdir()
    (folder / "0001_a.sql").write_text("CREATE TABLE notes (id INTEGER PRIMARY KEY, body TEXT);")
    conn = connect(tmp_path / "t.db")
    migrate(conn, folder)
    conn.execute("INSERT INTO notes (body) VALUES ('keep me')")
    conn.commit()

    (folder / "0002_b.sql").write_text("ALTER TABLE notes ADD COLUMN tag TEXT;")
    assert migrate(conn, folder) == [2]
    assert conn.execute("SELECT body FROM notes").fetchone()[0] == "keep me"


def test_failed_migration_changes_nothing(tmp_path):
    folder = tmp_path / "migrations"
    folder.mkdir()
    (folder / "0001_bad.sql").write_text("CREATE TABLE ok (id INTEGER); THIS IS NOT SQL;")
    conn = connect(tmp_path / "t.db")
    with pytest.raises(sqlite3.Error):
        migrate(conn, folder)
    assert "ok" not in tables(conn)
    assert conn.execute("SELECT COUNT(*) FROM schema_migrations").fetchone()[0] == 0
