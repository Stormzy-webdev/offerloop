"""Master CV endpoints: facts (versioned) and contact details."""

from __future__ import annotations

import sqlite3

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ValidationError

from ..cv.contact import Contact, get_contact, save_contact
from ..cv.facts import Fact, FactSet, FactVersion, FactVersionSummary, current_version, list_versions, save_version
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


@router.get("/versions")
def read_versions(conn: sqlite3.Connection = Depends(get_db)) -> list[FactVersionSummary]:
    return list_versions(conn)


@router.get("/contact")
def read_contact(conn: sqlite3.Connection = Depends(get_db)) -> Contact:
    return get_contact(conn)


@router.put("/contact")
def write_contact(body: Contact, conn: sqlite3.Connection = Depends(get_db)) -> Contact:
    return save_contact(conn, body)
