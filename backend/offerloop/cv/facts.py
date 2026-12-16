"""The master CV as structured facts.

A fact is one small, true statement about the user: a skill group, a job, one
bullet under a job, a project, a qualification. Each has a stable `key`
(for example `job.lantern.b3`) that tailored CV lines point back to, so code
can check every tailored line against what it came from.

Facts are versioned as whole snapshots: saving any change stores a complete
new copy, and old versions never change. A "CV version" is just the id of
one snapshot. With about a hundred small facts this is simpler and safer
than tracking row-by-row edits.
"""

from __future__ import annotations

import json
import re
import sqlite3
from datetime import datetime, timezone
from typing import Literal

from pydantic import BaseModel, Field, field_validator, model_validator

FactKind = Literal["profile", "skill", "job", "bullet", "project", "education", "extra"]

# Which kinds a bullet may hang under. A bullet under a bullet is a sub-point
# (a museum-tour bullet with its sub-points is an example).
_BULLET_PARENTS = {"job", "project", "education", "bullet"}
_KEY_PATTERN = re.compile(r"^[a-z0-9][a-z0-9_.-]*$")


class Fact(BaseModel):
    """One fact. Which optional fields are used depends on `kind`."""

    key: str
    kind: FactKind
    parent: str | None = None
    # A fact marked proposed is shown on the Master CV screen for approval
    # and is never used for tailoring until the user approves it.
    proposed: bool = False

    text: str = ""            # profile, bullet, education/extra description
    label: str = ""           # skill group name ("Frontend"), extra label ("Languages")
    items: list[str] = Field(default_factory=list)  # skill names in a skill group
    title: str = ""           # job title or qualification name
    employer: str = ""        # job
    institution: str = ""     # education
    name: str = ""            # project
    stack: list[str] = Field(default_factory=list)  # project technologies
    link: str = ""            # project link (never checked over the internet)
    note: str = ""            # short right-hand note, e.g. "In progress", "Personal tool"
    start: str = ""           # dates as shown on the CV, e.g. "Apr 2024"
    end: str = ""

    @field_validator("key")
    @classmethod
    def _key_format(cls, value: str) -> str:
        if not _KEY_PATTERN.match(value):
            raise ValueError(f"Fact key '{value}' may only use lowercase letters, digits, '.', '_' and '-'")
        return value


class FactSet(BaseModel):
    """All facts in one version, checked for consistency."""

    facts: list[Fact]

    @model_validator(mode="after")
    def _consistent(self) -> "FactSet":
        by_key: dict[str, Fact] = {}
        for fact in self.facts:
            if fact.key in by_key:
                raise ValueError(f"Duplicate fact key: {fact.key}")
            by_key[fact.key] = fact
        for fact in self.facts:
            if fact.kind == "bullet":
                parent = by_key.get(fact.parent or "")
                if parent is None:
                    raise ValueError(f"Bullet {fact.key} points to missing parent '{fact.parent}'")
                if parent.kind not in _BULLET_PARENTS:
                    raise ValueError(f"Bullet {fact.key} can't sit under a {parent.kind}")
            elif fact.parent is not None:
                raise ValueError(f"Only bullets have a parent ({fact.key} is a {fact.kind})")
        return self

    def by_key(self) -> dict[str, Fact]:
        return {f.key: f for f in self.facts}

    def approved(self) -> "FactSet":
        """Only the facts tailoring may use (proposed ones, and bullets under them, are left out)."""
        proposed = {f.key for f in self.facts if f.proposed}
        # A bullet whose parent (or grandparent) is proposed is also left out.
        changed = True
        while changed:
            changed = False
            for f in self.facts:
                if f.key not in proposed and f.parent in proposed:
                    proposed.add(f.key)
                    changed = True
        return FactSet(facts=[f for f in self.facts if f.key not in proposed])


class FactVersion(BaseModel):
    id: int
    created_at: str
    note: str
    facts: list[Fact]


class FactVersionSummary(BaseModel):
    id: int
    created_at: str
    note: str
    fact_count: int


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _snapshot_json(facts: FactSet) -> str:
    # sort_keys makes two identical fact sets produce identical text, so
    # "nothing changed" is a plain string comparison.
    return json.dumps([f.model_dump() for f in facts.facts], ensure_ascii=False, sort_keys=True)


def current_version(conn: sqlite3.Connection) -> FactVersion | None:
    row = conn.execute("SELECT * FROM fact_versions ORDER BY id DESC LIMIT 1").fetchone()
    return _row_to_version(row) if row else None


def get_version(conn: sqlite3.Connection, version_id: int) -> FactVersion | None:
    row = conn.execute("SELECT * FROM fact_versions WHERE id = ?", (version_id,)).fetchone()
    return _row_to_version(row) if row else None


def _row_to_version(row: sqlite3.Row) -> FactVersion:
    facts = [Fact.model_validate(f) for f in json.loads(row["snapshot_json"])]
    return FactVersion(id=row["id"], created_at=row["created_at"], note=row["note"], facts=facts)


def save_version(conn: sqlite3.Connection, facts: FactSet, note: str = "") -> FactVersion:
    """Store a new version, unless the facts are identical to the current one."""
    snapshot = _snapshot_json(facts)
    latest = conn.execute("SELECT id, snapshot_json FROM fact_versions ORDER BY id DESC LIMIT 1").fetchone()
    if latest and latest["snapshot_json"] == snapshot:
        version = get_version(conn, latest["id"])
        assert version is not None
        return version
    cursor = conn.execute(
        "INSERT INTO fact_versions (created_at, note, snapshot_json) VALUES (?, ?, ?)",
        (_now(), note, snapshot),
    )
    conn.commit()
    version = get_version(conn, int(cursor.lastrowid or 0))
    assert version is not None
    return version


def list_versions(conn: sqlite3.Connection) -> list[FactVersionSummary]:
    rows = conn.execute(
        "SELECT id, created_at, note, json_array_length(snapshot_json) AS n FROM fact_versions ORDER BY id DESC"
    ).fetchall()
    return [FactVersionSummary(id=r["id"], created_at=r["created_at"], note=r["note"], fact_count=r["n"]) for r in rows]
