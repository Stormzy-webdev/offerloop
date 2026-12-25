"""Master CV endpoints: facts (versioned) and contact details."""

from __future__ import annotations

import sqlite3

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ValidationError

from ..cv.contact import Contact, get_contact, save_contact
from ..cv.diff import describe, fact_diff
from ..cv.facts import (Fact, FactSet, FactVersion, FactVersionSummary, current_version, get_version, list_versions,
                        save_version)
from ..questions import QuestionBoard, question_board
from .deps import get_db

router = APIRouter(prefix="/api/cv", tags=["cv"])


class CurrentFacts(BaseModel):
    version: FactVersion | None


class SaveFactsRequest(BaseModel):
    facts: list[Fact]
    note: str = ""


@router.get("/facts")
def read_facts(conn: sqlite3.Connection = Depends(get_db)) -> CurrentFacts:
    return CurrentFacts(version=current_version(conn))


@router.put("/facts")
def write_facts(body: SaveFactsRequest, conn: sqlite3.Connection = Depends(get_db)) -> FactVersion:
    try:
        fact_set = FactSet(facts=body.facts)
    except ValidationError as error:
        # Show the first problem in plain words (e.g. "Duplicate fact key: ...").
        raise HTTPException(status_code=422, detail=error.errors()[0]["msg"].removeprefix("Value error, "))
    return save_version(conn, fact_set, body.note)


@router.get("/questions")
def read_questions(conn: sqlite3.Connection = Depends(get_db)) -> QuestionBoard:
    """Claude's open questions from every job, and which facts came from an answer."""
    return question_board(conn)


@router.get("/versions")
def read_versions(conn: sqlite3.Connection = Depends(get_db)) -> list[FactVersionSummary]:
    return list_versions(conn)


@router.get("/versions/{version_id}/changes")
def version_changes(version_id: int, conn: sqlite3.Connection = Depends(get_db)) -> list[str]:
    """What this version changed compared with the one before it, in words."""
    version = get_version(conn, version_id)
    if version is None:
        raise HTTPException(status_code=404, detail="Version not found")
    row = conn.execute("SELECT id FROM fact_versions WHERE id < ? ORDER BY id DESC LIMIT 1", (version_id,)).fetchone()
    if row is None:
        return ["The first version"]
    before = get_version(conn, row["id"])
    assert before is not None
    old, new = FactSet(facts=before.facts), FactSet(facts=version.facts)
    return describe(fact_diff(old, new), old, new) or ["Nothing in the facts changed"]


@router.post("/versions/{version_id}/restore")
def restore_version(version_id: int, conn: sqlite3.Connection = Depends(get_db)) -> FactVersion:
    """Save an old version again as the newest one. Nothing is deleted: the history keeps every version."""
    version = get_version(conn, version_id)
    if version is None:
        raise HTTPException(status_code=404, detail="Version not found")
    return save_version(conn, FactSet(facts=version.facts), f"Restored version {version_id}")


@router.get("/contact")
def read_contact(conn: sqlite3.Connection = Depends(get_db)) -> Contact:
    return get_contact(conn)


@router.put("/contact")
def write_contact(body: Contact, conn: sqlite3.Connection = Depends(get_db)) -> Contact:
    return save_contact(conn, body)
