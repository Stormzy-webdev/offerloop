"""Jobs and their analyses."""

from __future__ import annotations

import sqlite3

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field

from ..ai.engine import AIError
from ..ai.manual import extract_json
from ..ai.prompt import build_prompt, manual_prompt_text
from ..analyses import (
    Analysis,
    NoFactsError,
    active_analyses,
    get_analysis,
    latest_for_job,
    mark_failed,
    request_analysis,
    save_manual_reply,
    validate_reply,
)
from ..cv.facts import FactSet, current_version
from ..jobs import Job, create_job, get_job, list_jobs
from ..settings import get_settings
from ..usage import calls_today
from .deps import get_db

router = APIRouter(prefix="/api", tags=["jobs"])


class NewJob(BaseModel):
    raw_text: str = Field(min_length=1)


class JobWithAnalysis(BaseModel):
    job: Job
    analysis: Analysis | None


class ManualReply(BaseModel):
    text: str = Field(min_length=1)


class QueueItem(BaseModel):
    analysis_id: int
    job_id: int
    title: str | None
    company: str | None
    status: str


def _job_or_404(conn: sqlite3.Connection, job_id: int) -> Job:
    job = get_job(conn, job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="Job not found")
    return job


@router.post("/jobs", status_code=201)
def new_job(body: NewJob, conn: sqlite3.Connection = Depends(get_db)) -> Job:
    return create_job(conn, body.raw_text)


@router.get("/jobs")
def all_jobs(conn: sqlite3.Connection = Depends(get_db)) -> list[Job]:
    return list_jobs(conn)


@router.get("/jobs/{job_id}")
def one_job(job_id: int, conn: sqlite3.Connection = Depends(get_db)) -> JobWithAnalysis:
    return JobWithAnalysis(job=_job_or_404(conn, job_id), analysis=latest_for_job(conn, job_id))


@router.post("/jobs/{job_id}/analyse")
def analyse(job_id: int, request: Request, conn: sqlite3.Connection = Depends(get_db)) -> Analysis:
    """Queue an analysis (or return a cached one). Only ever called from a click."""
    job = _job_or_404(conn, job_id)
    settings = get_settings(conn)
    try:
        analysis, needs_worker = request_analysis(conn, job.id, job.raw_text, settings.model)
    except NoFactsError as error:
        raise HTTPException(status_code=409, detail=str(error))
    if needs_worker:
        # Say so now rather than after queueing (the worker checks again before each attempt).
        if calls_today(conn) >= settings.daily_limit:
            mark_failed(conn, analysis.id, AIError("daily_limit", "Daily limit reached."))
            raise HTTPException(
                status_code=429,
                detail=f"You've used today's {settings.daily_limit} Claude calls. It resets at midnight. "
                "You can raise the limit in Settings or use 'Copy prompt'.",
            )
        request.app.state.worker.submit(analysis.id)
    return analysis


@router.get("/analyses/{analysis_id}")
def one_analysis(analysis_id: int, conn: sqlite3.Connection = Depends(get_db)) -> Analysis:
    analysis = get_analysis(conn, analysis_id)
    if analysis is None:
        raise HTTPException(status_code=404, detail="Analysis not found")
    return analysis


@router.post("/analyses/{analysis_id}/cancel")
def cancel(analysis_id: int, request: Request, conn: sqlite3.Connection = Depends(get_db)) -> Analysis:
    analysis = one_analysis(analysis_id, conn)
    if analysis.status not in ("queued", "running"):
        raise HTTPException(status_code=409, detail="This analysis isn't waiting or running.")
    request.app.state.worker.cancel(analysis_id)
    if analysis.status == "queued":
        # Show it as cancelled at once; the worker skips it when its turn comes.
        mark_failed(conn, analysis_id, AIError("cancelled", "Analysis cancelled."))
    return one_analysis(analysis_id, conn)


@router.get("/queue")
def analysis_queue(conn: sqlite3.Connection = Depends(get_db)) -> list[QueueItem]:
    items = []
    for analysis in active_analyses(conn):
        job = get_job(conn, analysis.job_id)
        items.append(QueueItem(analysis_id=analysis.id, job_id=analysis.job_id, status=analysis.status,
                               title=job.title if job else None, company=job.company if job else None))
    return items


@router.get("/jobs/{job_id}/manual-prompt")
def manual_prompt(job_id: int, conn: sqlite3.Connection = Depends(get_db)) -> dict:
    job = _job_or_404(conn, job_id)
    version = current_version(conn)
    if version is None:
        raise HTTPException(status_code=409, detail="Add your master CV facts before analysing a job.")
    prompt = build_prompt(job.raw_text, FactSet(facts=version.facts), get_settings(conn).model)
    return {"text": manual_prompt_text(prompt)}


@router.post("/jobs/{job_id}/manual-reply")
def manual_reply(job_id: int, body: ManualReply, conn: sqlite3.Connection = Depends(get_db)) -> Analysis:
    """A reply pasted back from the Claude app: same validation as any other."""
    job = _job_or_404(conn, job_id)
    try:
        reply = validate_reply(extract_json(body.text))
        return save_manual_reply(conn, job.id, job.raw_text, reply)
    except AIError as error:
        raise HTTPException(status_code=422, detail=error.message)
    except NoFactsError as error:
        raise HTTPException(status_code=409, detail=str(error))
