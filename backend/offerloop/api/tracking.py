"""Statuses after applying, follow-ups and the home screen summary."""

from __future__ import annotations

import sqlite3
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from ..jobs import Job
from ..tracking import Status, Summary, TrackingError, follow_up, set_status, summary
from .deps import get_db

router = APIRouter(prefix="/api", tags=["tracking"])


class StatusChange(BaseModel):
    status: Status
    # Only for Undo on the Pipeline: the follow-up date a job had before it was moved.
    restore_follow_up_on: str | None = None


class FollowUpAction(BaseModel):
    action: Literal["done", "snooze"]


@router.get("/summary")
def read_summary(conn: sqlite3.Connection = Depends(get_db)) -> Summary:
    return summary(conn)


@router.put("/jobs/{job_id}/status")
def change_status(job_id: int, body: StatusChange, conn: sqlite3.Connection = Depends(get_db)) -> Job:
    try:
        return set_status(conn, job_id, body.status, body.restore_follow_up_on)
    except TrackingError as error:
        raise HTTPException(409, str(error)) from error


@router.post("/jobs/{job_id}/follow-up")
def handle_follow_up(job_id: int, body: FollowUpAction, conn: sqlite3.Connection = Depends(get_db)) -> Job:
    try:
        return follow_up(conn, job_id, body.action)
    except TrackingError as error:
        raise HTTPException(409, str(error)) from error
