"""Jobs, their analyses, the tailored CV and the questions."""

from __future__ import annotations

import sqlite3
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, Field

from ..ai.engine import AIError
from ..ai.manual import extract_json
from ..ai.prompt import build_prompt, manual_prompt_text
from ..analyses import (
    Analysis,
    NoFactsError,
    active_analyses,
    get_analysis,
    mark_failed,
    request_analysis,
    save_manual_reply,
    validate_reply,
)
from ..cv.facts import FactSet, current_version, get_version
from ..events import job_events, record_event
from ..csv_export import applications_csv
from ..domain.normalise import text_hash
from ..jobs import Duplicate, Job, delete_job, find_duplicates, get_job, set_notes, update_fields
from ..jobs import create_job as create_job_row
from ..jobview import JobListItem, JobView, job_list, job_view
from ..postprocess import finish_analysis
from ..questions import QuestionError, answer_question, answered_questions
from ..settings import get_settings
from ..tailoring import (LineError, TailoredCV, accept_all, add_fact_line, apply_action, get_tailored_cv, headline_action,
                         edit_headline, move_project, remove_added_line)
from ..ai.polish import Polished, polish
from ..ai.review import Review, review
from ..config import personal_rules
from ..domain.cvrules import repair_reply
from ..usage import calls_today, finish_call, record_call
from .deps import get_db

router = APIRouter(prefix="/api", tags=["jobs"])


class NewJob(BaseModel):
    raw_text: str = Field(min_length=1)


class NewJobResult(BaseModel):
    job: Job
    duplicates: list[Duplicate]
    already_saved: bool = False  # True when this exact advert was saved before: that job is returned


class ManualReply(BaseModel):
    text: str = Field(min_length=1)


class QueueItem(BaseModel):
    analysis_id: int
    job_id: int
    title: str | None
    company: str | None
    status: str


class LineAction(BaseModel):
    action: Literal["accept", "reject", "edit", "override", "add_source", "pin", "unpin"]
    text: str | None = None


class AcceptAllResult(BaseModel):
    tailored: TailoredCV
    left_blocked: int


class Answer(BaseModel):
    answer: Literal["yes", "no"]
    fact_text: str | None = None
    place: str | None = None   # a job or project key: the answer becomes a bullet under it


class PolishRequest(BaseModel):
    text: str = Field(min_length=1, max_length=1000)


def _job_or_404(conn: sqlite3.Connection, job_id: int) -> Job:
    job = get_job(conn, job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="Job not found")
    return job


# ---- Jobs ------------------------------------------------------------------

@router.post("/jobs", status_code=201)
def new_job(body: NewJob, conn: sqlite3.Connection = Depends(get_db)) -> NewJobResult:
    """Save a pasted advert immediately, and say if it looks like one already saved."""
    # The exact same advert pasted twice: open the one already saved instead of making a copy.
    earlier = conn.execute("SELECT id FROM jobs WHERE norm_hash = ? ORDER BY id LIMIT 1", (text_hash(body.raw_text),)).fetchone()
    if earlier:
        return NewJobResult(job=_job_or_404(conn, earlier["id"]), duplicates=[], already_saved=True)
    job = create_job_row(conn, body.raw_text)
    record_event(conn, job.id, "saved")
    return NewJobResult(job=job, duplicates=find_duplicates(conn, job))


@router.get("/jobs")
def all_jobs(conn: sqlite3.Connection = Depends(get_db)) -> list[JobListItem]:
    return job_list(conn)


@router.get("/applications.csv")
def export_csv(conn: sqlite3.Connection = Depends(get_db)) -> Response:
    """Every job as a spreadsheet; the browser downloads it."""
    return Response(
        content=applications_csv(conn),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="offerloop-applications.csv"'},
    )


class Notes(BaseModel):
    text: str


@router.put("/jobs/{job_id}/notes")
def save_notes(job_id: int, body: Notes, conn: sqlite3.Connection = Depends(get_db)) -> Job:
    _job_or_404(conn, job_id)
    try:
        return set_notes(conn, job_id, body.text)
    except ValueError as error:
        raise HTTPException(status_code=422, detail=str(error))


@router.get("/jobs/{job_id}")
def one_job(job_id: int, conn: sqlite3.Connection = Depends(get_db)) -> JobView:
    view = job_view(conn, job_id)
    if view is None:
        raise HTTPException(status_code=404, detail="Job not found")
    return view


@router.patch("/jobs/{job_id}")
def edit_job(job_id: int, changes: dict[str, str | None], conn: sqlite3.Connection = Depends(get_db)) -> Job:
    _job_or_404(conn, job_id)
    try:
        return update_fields(conn, job_id, changes)
    except ValueError as error:
        raise HTTPException(status_code=422, detail=str(error))


@router.delete("/jobs/{job_id}")
def remove_job(job_id: int, conn: sqlite3.Connection = Depends(get_db)) -> dict:
    """Delete a job you never applied for (and its analyses)."""
    _job_or_404(conn, job_id)
    try:
        delete_job(conn, job_id)
    except ValueError as error:
        raise HTTPException(status_code=422, detail=str(error))
    return {"ok": True}


@router.post("/jobs/{job_id}/cv-change/dismiss")
def dismiss_cv_change(job_id: int, conn: sqlite3.Connection = Depends(get_db)) -> dict:
    """"Not now" on the Master CV changed banner. A later edit of the Master CV shows it again."""
    _job_or_404(conn, job_id)
    version = current_version(conn)
    if version is not None:
        record_event(conn, job_id, "cv_change_dismissed", {"fact_version_id": version.id})
    return {"ok": True}


@router.get("/jobs/{job_id}/events")
def events(job_id: int, conn: sqlite3.Connection = Depends(get_db)) -> list[dict]:
    _job_or_404(conn, job_id)
    return job_events(conn, job_id)


# ---- Analysis --------------------------------------------------------------

@router.post("/jobs/{job_id}/analyse")
def analyse(job_id: int, request: Request, conn: sqlite3.Connection = Depends(get_db)) -> Analysis:
    """Queue an analysis (or reuse a cached one). Only ever called from a click."""
    job = _job_or_404(conn, job_id)
    settings = get_settings(conn)
    try:
        analysis, outcome = request_analysis(conn, job.id, job.raw_text, settings.model)
    except NoFactsError as error:
        raise HTTPException(status_code=409, detail=str(error))
    if outcome == "cached":
        finish_analysis(conn, analysis.id)
    elif outcome == "queued":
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
def manual_prompt(job_id: int, request: Request, conn: sqlite3.Connection = Depends(get_db)) -> dict:
    job = _job_or_404(conn, job_id)
    version = current_version(conn)
    if version is None:
        raise HTTPException(status_code=409, detail="Add your master CV facts before analysing a job.")
    prompt = build_prompt(job.raw_text, FactSet(facts=version.facts), get_settings(conn).model, answered_questions(conn),
                          personal_rules(request.app.state.paths.root))
    return {"text": manual_prompt_text(prompt)}


@router.post("/jobs/{job_id}/manual-reply")
def manual_reply(job_id: int, body: ManualReply, conn: sqlite3.Connection = Depends(get_db)) -> Analysis:
    """A reply pasted back from the Claude app: same validation and fact checks as any other."""
    job = _job_or_404(conn, job_id)
    try:
        reply = validate_reply(extract_json(body.text))
        version = current_version(conn)
        if version is not None:
            # No retry is possible here, but code can still fill what a pasted reply left out.
            reply, _ = repair_reply(reply, FactSet(facts=version.facts))
        analysis = save_manual_reply(conn, job.id, job.raw_text, reply)
    except AIError as error:
        raise HTTPException(status_code=422, detail=error.message)
    except NoFactsError as error:
        raise HTTPException(status_code=409, detail=str(error))
    finish_analysis(conn, analysis.id)
    return analysis


# ---- Tailored CV -----------------------------------------------------------

def _cv_and_facts(conn: sqlite3.Connection, tailored_id: int) -> tuple[TailoredCV, FactSet]:
    cv = get_tailored_cv(conn, tailored_id)
    if cv is None:
        raise HTTPException(status_code=404, detail="Tailored CV not found")
    version = get_version(conn, cv.fact_version_id)
    return cv, FactSet(facts=version.facts if version else [])


@router.patch("/tailored/{tailored_id}/lines/{line_id}")
def line_action(tailored_id: int, line_id: str, body: LineAction, conn: sqlite3.Connection = Depends(get_db)) -> TailoredCV:
    cv, facts = _cv_and_facts(conn, tailored_id)
    try:
        return apply_action(conn, cv, line_id, body.action, body.text, facts)
    except LineError as error:
        raise HTTPException(status_code=409, detail=str(error))


class AddLine(BaseModel):
    fact_key: str


@router.post("/tailored/{tailored_id}/lines")
def add_line(tailored_id: int, body: AddLine, conn: sqlite3.Connection = Depends(get_db)) -> TailoredCV:
    """Add back a bullet Claude left out, in your facts' own words. No Claude call."""
    cv, facts = _cv_and_facts(conn, tailored_id)
    try:
        return add_fact_line(conn, cv, body.fact_key, facts)
    except LineError as error:
        raise HTTPException(status_code=409, detail=str(error))


@router.delete("/tailored/{tailored_id}/lines/{line_id}")
def remove_line(tailored_id: int, line_id: str, conn: sqlite3.Connection = Depends(get_db)) -> TailoredCV:
    cv, _ = _cv_and_facts(conn, tailored_id)
    try:
        return remove_added_line(conn, cv, line_id)
    except LineError as error:
        raise HTTPException(status_code=409, detail=str(error))


class MoveProject(BaseModel):
    direction: Literal["up", "down"]


@router.post("/tailored/{tailored_id}/projects/{project_key}/move")
def project_move(tailored_id: int, project_key: str, body: MoveProject, conn: sqlite3.Connection = Depends(get_db)) -> TailoredCV:
    """Move a project up or down the CV (projects print in the order their lines come)."""
    cv, facts = _cv_and_facts(conn, tailored_id)
    try:
        return move_project(conn, cv, project_key, body.direction, facts)
    except LineError as error:
        raise HTTPException(status_code=409, detail=str(error))


class HeadlineAction(BaseModel):
    action: Literal["accept", "reject", "edit"]
    text: str | None = None   # for "edit": your own headline


@router.patch("/tailored/{tailored_id}/headline")
def headline(tailored_id: int, body: HeadlineAction, conn: sqlite3.Connection = Depends(get_db)) -> TailoredCV:
    cv, facts = _cv_and_facts(conn, tailored_id)
    try:
        if body.action == "edit":
            job = get_job(conn, cv.job_id)
            return edit_headline(conn, cv, body.text or "", facts, (job.title if job else "") or "")
        return headline_action(conn, cv, body.action)
    except LineError as error:
        raise HTTPException(status_code=409, detail=str(error))


@router.post("/tailored/{tailored_id}/accept-all")
def line_accept_all(tailored_id: int, conn: sqlite3.Connection = Depends(get_db)) -> AcceptAllResult:
    cv, _ = _cv_and_facts(conn, tailored_id)
    cv, left = accept_all(conn, cv)
    return AcceptAllResult(tailored=cv, left_blocked=left)


# ---- Questions -------------------------------------------------------------

@router.post("/fact-questions/{question_id}/polish")
def polish_answer(question_id: int, body: PolishRequest, request: Request,
                  conn: sqlite3.Connection = Depends(get_db)) -> Polished:
    """Rewrite your answer as a CV bullet in your Master CV's style. One Claude call, only on click."""
    row = conn.execute("SELECT question FROM fact_questions WHERE id = ?", (question_id,)).fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail="Question not found")
    worker = request.app.state.worker
    if worker.busy:
        raise HTTPException(status_code=409, detail="Claude is busy with an analysis. Polish once it has finished.")
    settings = get_settings(conn)
    if calls_today(conn) >= settings.daily_limit:
        raise HTTPException(status_code=409, detail=f"You've used all {settings.daily_limit} Claude calls for today.")
    version = current_version(conn)
    if version is None:
        raise HTTPException(status_code=409, detail="Add your Master CV first.")
    call_id = record_call(conn, None, 1)   # counts toward the daily limit, like an analysis
    try:
        result = polish(worker.engine_factory(), row["question"], body.text, FactSet(facts=version.facts), settings.model)
    except AIError as error:
        finish_call(conn, call_id, error.kind)
        raise HTTPException(status_code=409, detail=error.message)
    finish_call(conn, call_id, "ok")
    return result

@router.post("/jobs/{job_id}/review")
def second_opinion(job_id: int, request: Request, conn: sqlite3.Connection = Depends(get_db)) -> Review:
    """A second opinion on the finished CV. One Claude call, only on click; it never changes the CV itself."""
    view = job_view(conn, job_id)
    if view is None:
        raise HTTPException(status_code=404, detail="Job not found")
    if view.tailored is None:
        raise HTTPException(status_code=409, detail="Analyse the job first, so there is a CV to look at.")
    worker = request.app.state.worker
    if worker.busy:
        raise HTTPException(status_code=409, detail="Claude is busy with an analysis. Ask again once it has finished.")
    settings = get_settings(conn)
    if calls_today(conn) >= settings.daily_limit:
        raise HTTPException(status_code=409, detail=f"You've used all {settings.daily_limit} Claude calls for today.")
    version = get_version(conn, view.tailored.fact_version_id)
    if version is None:
        raise HTTPException(status_code=409, detail="The Master CV version this CV was made from is missing.")
    failures = [item.detail for item in view.checklist if item.severity == "fix" and not item.passed]
    call_id = record_call(conn, None, 1)   # counts toward the daily limit, like an analysis
    try:
        result = review(worker.engine_factory(), view.tailored, FactSet(facts=version.facts), view.job.raw_text, failures, settings.model)
    except AIError as error:
        finish_call(conn, call_id, error.kind)
        raise HTTPException(status_code=409, detail=error.message)
    finish_call(conn, call_id, "ok")
    return result


@router.post("/fact-questions/{question_id}/answer")
def answer(question_id: int, body: Answer, conn: sqlite3.Connection = Depends(get_db)) -> dict:
    try:
        new_key = answer_question(conn, question_id, body.answer, body.fact_text, body.place)
    except QuestionError as error:
        raise HTTPException(status_code=422, detail=str(error))
    return {"new_fact_key": new_key}
