"""Contact details, stored once (single row in the `contact` table)."""

from __future__ import annotations

import sqlite3

from pydantic import BaseModel


class Contact(BaseModel):
    name: str = ""
    headline: str = ""
    email: str = ""
    phone: str = ""
    location: str = ""
    linkedin: str = ""
    github: str = ""
    portfolio: str = ""


_FIELDS = list(Contact.model_fields)


def get_contact(conn: sqlite3.Connection) -> Contact:
    row = conn.execute("SELECT * FROM contact WHERE id = 1").fetchone()
    return Contact(**{f: row[f] for f in _FIELDS}) if row else Contact()


def save_contact(conn: sqlite3.Connection, contact: Contact) -> Contact:
    values = contact.model_dump()
    columns = ", ".join(_FIELDS)
    placeholders = ", ".join(f":{f}" for f in _FIELDS)
    updates = ", ".join(f"{f} = excluded.{f}" for f in _FIELDS)
    # Insert the single row the first time, update it after that.
    conn.execute(
        f"INSERT INTO contact (id, {columns}) VALUES (1, {placeholders}) ON CONFLICT (id) DO UPDATE SET {updates}",
        values,
    )
    conn.commit()
    return get_contact(conn)
