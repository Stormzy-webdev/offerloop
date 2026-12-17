"""People you contact about a job, and "message sent"."""

from __future__ import annotations

import sqlite3

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from ..jobs import get_job
from ..people import (People, Person, add_person, delete_person, get_person, job_people, log_message, undo_message,
                      update_person)
from .deps import get_db

router = APIRouter(prefix="/api", tags=["people"])


class PersonBody(BaseModel):
    name: str
    role: str = ""
    link: str = ""
    note: str = ""


class MessageBody(BaseModel):
    person_id: int | None = None


def _job_or_404(conn: sqlite3.Connection, job_id: int) -> None:
    if get_job(conn, job_id) is None:
        raise HTTPException(status_code=404, detail="Job not found")


@router.get("/jobs/{job_id}/people")
def people(job_id: int, conn: sqlite3.Connection = Depends(get_db)) -> People:
    _job_or_404(conn, job_id)
    return job_people(conn, job_id)


@router.post("/jobs/{job_id}/people", status_code=201)
def new_person(job_id: int, body: PersonBody, conn: sqlite3.Connection = Depends(get_db)) -> Person:
    _job_or_404(conn, job_id)
    try:
        return add_person(conn, job_id, body.name, body.role, body.link, body.note)
    except ValueError as error:
        raise HTTPException(status_code=422, detail=str(error))


@router.put("/people/{person_id}")
def edit_person(person_id: int, body: PersonBody, conn: sqlite3.Connection = Depends(get_db)) -> Person:
    if get_person(conn, person_id) is None:
        raise HTTPException(status_code=404, detail="Person not found")
    try:
        return update_person(conn, person_id, body.name, body.role, body.link, body.note)
    except ValueError as error:
        raise HTTPException(status_code=422, detail=str(error))


@router.delete("/people/{person_id}")
def remove_person(person_id: int, conn: sqlite3.Connection = Depends(get_db)) -> dict:
    if get_person(conn, person_id) is None:
        raise HTTPException(status_code=404, detail="Person not found")
    delete_person(conn, person_id)
    return {"ok": True}


@router.post("/jobs/{job_id}/messages", status_code=201)
def message_sent(job_id: int, body: MessageBody, conn: sqlite3.Connection = Depends(get_db)) -> People:
    """"I sent a message": counts toward the weekly goal. Offerloop sends nothing itself."""
    _job_or_404(conn, job_id)
    if body.person_id is not None:
        person = get_person(conn, body.person_id)
        if person is None or person.job_id != job_id:
            raise HTTPException(status_code=422, detail="That person isn't on this job.")
    log_message(conn, job_id, body.person_id)
    return job_people(conn, job_id)


@router.delete("/messages/{event_id}")
def undo_message_sent(event_id: int, conn: sqlite3.Connection = Depends(get_db)) -> dict:
    if not undo_message(conn, event_id):
        raise HTTPException(status_code=404, detail="Message not found")
    return {"ok": True}
