"""The daily Windows reminder. PowerShell is faked everywhere (see conftest.fake_windows)."""

from __future__ import annotations

from datetime import timedelta

import pytest

from offerloop import remind, reminders
from offerloop.db import connect, open_and_migrate
from offerloop.paths import DataPaths
from offerloop.reminders import DailyReminder, ReminderError, message, todays_message
from offerloop.tracking import today


@pytest.fixture(autouse=True)
def own_data(monkeypatch, paths):
    """Treat the test folder as the user's own data. The switch refuses any other folder."""
    monkeypatch.setattr(reminders, "REAL_DATA", paths.root)


def add_job(conn, status, follow_up_on=None, closing_date=None, company="Lantern Logistics"):
    conn.execute(
        "INSERT INTO jobs (created_at, raw_text, norm_hash, company, status, follow_up_on, closing_date)"
        " VALUES ('2026-01-01T00:00:00+00:00', 'advert', ?, ?, ?, ?, ?)",
        (f"{status}{follow_up_on}{closing_date}{company}", company, status, follow_up_on, closing_date),
    )
    conn.commit()


def make_db(paths: DataPaths, due: bool = True) -> None:
    conn = open_and_migrate(paths.db)
    soon = (today() + timedelta(days=2)).isoformat()
    later = (today() + timedelta(days=30)).isoformat()
    if due:
        add_job(conn, "applied", follow_up_on=today().isoformat())
        add_job(conn, "applied", follow_up_on=today().isoformat(), company="Harborlight Systems")
        add_job(conn, "saved", closing_date=soon)
    else:
        add_job(conn, "applied", follow_up_on=later)
        add_job(conn, "saved", closing_date=later)
    conn.close()


@pytest.mark.parametrize(
    "follow_ups, closing, text",
    [
        (0, 0, None),
        (1, 0, "1 follow-up due"),
        (2, 0, "2 follow-ups due"),
        (0, 1, "1 advert closing soon"),
        (2, 3, "2 follow-ups due, 3 adverts closing soon"),
    ],
)
def test_message_wording(follow_ups, closing, text):
    assert message(follow_ups, closing) == text


def test_counts_today_without_changing_the_database(paths):
    make_db(paths)
    before = paths.db.read_bytes()
    assert todays_message(paths) == "2 follow-ups due, 1 advert closing soon"
    assert paths.db.read_bytes() == before


def test_entry_point_shows_counts_only(paths, fake_windows):
    make_db(paths)
    assert remind.main(["--data", str(paths.root), "--app-id", "Offerloop.Test"]) == 0
    [(script, values)] = fake_windows.calls
    assert script == reminders._TOAST
    assert values == {"OL_APPID": "Offerloop.Test", "OL_TITLE": "Offerloop", "OL_TEXT": "2 follow-ups due, 1 advert closing soon"}
    assert "Harborlight" not in str(values)
    assert "Notification shown" in (paths.logs / "reminder.log").read_text(encoding="utf-8")


def test_nothing_due_means_no_notification(paths, fake_windows):
    make_db(paths, due=False)
    assert remind.main(["--data", str(paths.root)]) == 0
    assert fake_windows.calls == []


def test_missing_database_is_left_missing(tmp_path, fake_windows):
    folder = tmp_path / "nothing here"
    assert remind.main(["--data", str(folder)]) == 0
    assert not folder.exists() and fake_windows.calls == []


def test_older_database_is_not_migrated(paths, fake_windows):
    make_db(paths)
    conn = connect(paths.db)
    conn.execute("DELETE FROM schema_migrations WHERE version = (SELECT MAX(version) FROM schema_migrations)")
    conn.commit()
    conn.close()
    before = paths.db.read_bytes()
    assert todays_message(paths) is None
    assert paths.db.read_bytes() == before


def test_a_failed_notification_is_logged(paths, monkeypatch):
    make_db(paths)

    def refuse(script, values):
        raise ReminderError("Windows refused: no")

    monkeypatch.setattr(reminders, "run_powershell", refuse)
    assert remind.main(["--data", str(paths.root)]) == 1
    assert "Windows refused" in (paths.logs / "reminder.log").read_text(encoding="utf-8")


def test_a_demo_folder_cannot_touch_the_real_reminder(tmp_path, fake_windows):
    fake_windows.task = True   # the user's own reminder is on
    demo = DailyReminder(DataPaths(tmp_path / "demo"))
    assert demo.is_on() is False
    for on in (True, False):
        with pytest.raises(ReminderError, match="demo folder"):
            demo.set(on)
    assert fake_windows.task is True and fake_windows.calls == []


def test_switching_on_and_off(tmp_path, fake_windows, monkeypatch):
    folder = tmp_path / "it's my data"
    monkeypatch.setattr(reminders, "REAL_DATA", folder)
    reminder = DailyReminder(DataPaths(folder))
    assert reminder.is_on() is False

    reminder.set(True)
    assert reminder.is_on() is True
    script, values = fake_windows.calls[-2]
    assert script == reminders._REGISTER
    assert values["OL_TASK"] == "Offerloop daily reminder"
    assert f'--data "{folder.resolve()}"' in values["OL_ARGS"]   # quoted: the path has spaces
    assert "it's" not in script   # paths never become part of the script

    reminder.set(False)
    assert reminder.is_on() is False


def test_failed_switch_on_cleans_up(paths):
    scripts = []

    def run(script, values):
        scripts.append(script)
        if script == reminders._REGISTER:
            raise ReminderError("Windows refused: access denied")
        return ""

    with pytest.raises(ReminderError):
        DailyReminder(paths, run=run).set(True)
    assert scripts == [reminders._REGISTER, reminders._REMOVE]


def test_api(client, fake_windows):
    assert client.get("/api/system/reminder").json() == {"on": False}
    assert client.put("/api/system/reminder", json={"on": True}).json() == {"on": True}
    assert client.get("/api/system/reminder").json() == {"on": True}
    assert client.put("/api/system/reminder", json={"on": False}).json() == {"on": False}
    assert client.get("/api/system/reminder").json() == {"on": False}


def test_api_says_why_windows_refused(client, monkeypatch):
    def refuse(script, values):
        raise ReminderError("Windows refused: access denied")

    monkeypatch.setattr(reminders, "run_powershell", refuse)
    reply = client.put("/api/system/reminder", json={"on": True})
    assert reply.status_code == 500 and "access denied" in reply.json()["detail"]
