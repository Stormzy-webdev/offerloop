"""People you contact about a job, and the "message sent" log that counts toward the weekly goal.

People are added by hand: Offerloop never looks anyone up or collects details.
A sent message is an event (type "message_sent") so stats can use it later; undoing
one sets its undone_at, like Mark applied.
"""

from __future__ import annotations

import json
import sqlite3
from datetime import date, datetime, timezone

from pydantic import BaseModel

from .events import record_event


class Person(BaseModel):
    id: int
    job_id: int
    name: str
    role: str
    link: str
    note: str


class SentMessage(BaseModel):
    id: int          # the event id
    at: str
    person_id: int | None


class People(BaseModel):
    people: list[Person]
    messages: list[SentMessage]   # not undone, oldest first


def _person(row: sqlite3.Row) -> Person:
    return Person(id=row["id"], job_id=row["job_id"], name=row["name"], role=row["role"], link=row["link"], note=row["note"])


def get_person(conn: sqlite3.Connection, person_id: int) -> Person | None:
    row = conn.execute("SELECT * FROM people WHERE id = ?", (person_id,)).fetchone()
    return _person(row) if row else None


def add_person(conn: sqlite3.Connection, job_id: int, name: str, role: str = "", link: str = "", note: str = "") -> Person:
    name = name.strip()
    if not name:
        raise ValueError("A person needs a name.")
    cursor = conn.execute(
        "INSERT INTO people (job_id, name, role, link, note, created_at) VALUES (?, ?, ?, ?, ?, ?)",
        (job_id, name, role.strip(), link.strip(), note.strip(), datetime.now(timezone.utc).isoformat(timespec="seconds")),
    )
    conn.commit()
    return get_person(conn, int(cursor.lastrowid or 0))  # type: ignore[return-value]


def update_person(conn: sqlite3.Connection, person_id: int, name: str, role: str, link: str, note: str) -> Person:
    if not name.strip():
        raise ValueError("A person needs a name.")
    conn.execute("UPDATE people SET name = ?, role = ?, link = ?, note = ? WHERE id = ?",
                 (name.strip(), role.strip(), link.strip(), note.strip(), person_id))
    conn.commit()
    return get_person(conn, person_id)  # type: ignore[return-value]


def delete_person(conn: sqlite3.Connection, person_id: int) -> None:
    conn.execute("DELETE FROM people WHERE id = ?", (person_id,))
    conn.commit()


def job_people(conn: sqlite3.Connection, job_id: int) -> People:
    people = [_person(r) for r in conn.execute("SELECT * FROM people WHERE job_id = ? ORDER BY id", (job_id,)).fetchall()]
    messages = []
    for row in conn.execute("SELECT * FROM events WHERE job_id = ? AND type = 'message_sent' AND undone_at IS NULL ORDER BY id",
                            (job_id,)).fetchall():
        messages.append(SentMessage(id=row["id"], at=row["at"], person_id=json.loads(row["data_json"]).get("person_id")))
    return People(people=people, messages=messages)


def log_message(conn: sqlite3.Connection, job_id: int, person_id: int | None = None) -> int:
    """Record "I sent a message" (to a person, or just for this job). Returns the event id."""
    return record_event(conn, job_id, "message_sent", {"person_id": person_id})


def undo_message(conn: sqlite3.Connection, event_id: int) -> bool:
    cursor = conn.execute("UPDATE events SET undone_at = ? WHERE id = ? AND type = 'message_sent' AND undone_at IS NULL",
                          (datetime.now(timezone.utc).isoformat(timespec="seconds"), event_id))
    conn.commit()
    return cursor.rowcount > 0


def messages_since(conn: sqlite3.Connection, monday: date) -> int:
    """Messages sent (not undone) on or after this local date: the week runs Monday to Sunday."""
    count = 0
    for row in conn.execute("SELECT at FROM events WHERE type = 'message_sent' AND undone_at IS NULL").fetchall():
        if datetime.fromisoformat(row["at"]).astimezone().date() >= monday:
            count += 1
    return count
