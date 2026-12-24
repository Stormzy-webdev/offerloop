"""Everything the Job screen shows, assembled in one place.

One request returns the whole screen, so the frontend stays simple, and the
Phase 5 demo can store this exact shape as precomputed data.
"""

from __future__ import annotations

import json
import sqlite3
from datetime import date

from pydantic import BaseModel

from .ai.schema import AnalysisReply, InjectionFlag, Requirement
from .analyses import Analysis, latest_for_job
from .config import scoring_config, tailoring_rules
from .cv.contact import get_contact
from .cv.facts import FactSet, current_version, get_version
from .cv.diff import describe, fact_diff
from .events import job_events
from .domain.factcheck import FactChecker, LineCheck
from .domain.freshness import Freshness, freshness
from .exports import Export, latest_export
from .domain.title_guess import guess_title
from .domain.checklist import CheckItem, build_checklist
from .domain.heading import owner_of
from .domain.scoring import Chance, Score, contact_chance, verdict_sentence
from .jobs import Duplicate, Job, find_duplicates, get_job, list_jobs
from .questions import Question, open_questions
from .tailoring import LeftOut, TailoredCV, final_text, latest_tailored_cv, left_out, refresh_checks, refresh_originals
from .tracking import closes_in_days, follow_up_due
from .usage import local_now


MAX_QUESTIONS = 2


class FreshnessInfo(BaseModel):
    label: Freshness
    posted: str | None
    basis: str | None
    days_ago: int | None
    closing: str | None
    closing_in_days: int | None


class ScoreView(BaseModel):
    score: Score
    sentence: str
    contact_chance: Chance


class BestProjectView(BaseModel):
    fact_id: str
    name: str
    link: str
    why: str
    pitch: str
    check: LineCheck
    no_link: bool


class OutreachView(BaseModel):
    """A short message to the recruiter, drafted by Claude, for you to send yourself.

    It's checked against all your approved facts (it may mention any of them), so
    a technology, number or name you don't have is flagged before you copy it.
    """
    contact_type: str
    linkedin_search: str
    note: str
    check: LineCheck


class JobView(BaseModel):
    job: Job
    freshness: FreshnessInfo
    duplicates: list[Duplicate]
    analysis: Analysis | None
    score: ScoreView | None = None
    requirements: list[Requirement] = []
    injection_flags: list[InjectionFlag] = []
    tailored: TailoredCV | None = None
    best_projects: list[BestProjectView] = []
    questions: list[Question] = []
    export: Export | None = None      # the newest PDF made for this job
    # The Master CV was saved again after this analysis, so the tailored CV may
    # be missing new facts. Re-analysing uses the new version.
    cv_changed: bool = False
    cv_changes: list[str] = []            # what changed, in words ("Skills: Frontend changed")
    cv_changes_touch_cv: bool = False     # a changed or removed fact is one this tailored CV used
    outreach: OutreachView | None = None
    cover_note: OutreachView | None = None   # reuses the message shape: text in `note`, fact-checked
    own_headline: str = ""  # from your contact details; the PDF uses it unless you accept the tailored one
    checklist: list[CheckItem] = []   # "Before you send": every check on the CV as it stands (domain/checklist.py)
    left_out: list[LeftOut] = []
    cv_projects: list[dict[str, str]] = []   # the projects in this CV, in printed order: {key, name}   # bullets in your facts this CV doesn't use; you can add them back   # your tailoring rules, checked on the wording that will go in the PDF


def freshness_info(job: Job, today: date) -> FreshnessInfo:
    posted = date.fromisoformat(job.date_posted) if job.date_posted else None
    closing = date.fromisoformat(job.closing_date) if job.closing_date else None
    return FreshnessInfo(
        label=freshness(posted, today),
        posted=job.date_posted,
        basis=job.date_posted_basis,
        days_ago=(today - posted).days if posted else None,
        closing=job.closing_date,
        closing_in_days=(closing - today).days if closing else None,
    )


def _best_projects(reply: AnalysisReply, facts: FactSet) -> list[BestProjectView]:
    checker = FactChecker(facts)
    by_key = facts.approved().by_key()
    views = []
    for project in reply.best_projects:
        fact = by_key.get(project.fact_id)
        # The pitch may draw on the whole project, so its bullets count as evidence.
        check = checker.check(f"{project.why} {project.pitch}", [project.fact_id], with_children=True)
        views.append(BestProjectView(
            fact_id=project.fact_id, name=fact.name if fact else project.fact_id, link=fact.link if fact else "",
            why=project.why, pitch=project.pitch, check=check, no_link=not (fact and fact.link),
        ))
    return views


def _dismissed_for(conn: sqlite3.Connection, job_id: int, version_id: int) -> bool:
    """Was the "Master CV changed" banner dismissed for this version? (A newer edit shows it again.)"""
    return any(e["type"] == "cv_change_dismissed" and e["data"].get("fact_version_id") == version_id
               for e in job_events(conn, job_id))


def job_view(conn: sqlite3.Connection, job_id: int) -> JobView | None:
    job = get_job(conn, job_id)
    if job is None:
        return None
    today = local_now().date()
    info = freshness_info(job, today)
    view = JobView(job=job, freshness=info, duplicates=find_duplicates(conn, job), analysis=latest_for_job(conn, job_id),
                   export=latest_export(conn, job_id))
    analysis = view.analysis
    if analysis is None or analysis.status != "done" or analysis.reply is None:
        return view

    reply = analysis.reply
    row = conn.execute("SELECT parts_json FROM scores WHERE analysis_id = ? ORDER BY id DESC LIMIT 1", (analysis.id,)).fetchone()
    if row:
        score = Score.model_validate(json.loads(row["parts_json"]))
        # Contact chance depends on how old the posting is today, so it's recalculated on each view.
        chance = contact_chance(score, info.days_ago, has_referral=False, config=scoring_config())
        view.score = ScoreView(score=score, sentence=verdict_sentence(score, reply.top_strength, reply.top_gap),
                               contact_chance=chance)
    version = get_version(conn, analysis.fact_version_id)
    facts = FactSet(facts=version.facts) if version else FactSet(facts=[])
    view.own_headline = get_contact(conn).headline or ""
    now_version = current_version(conn)
    view.cv_changed = now_version is not None and now_version.id != analysis.fact_version_id
    diff = None
    if view.cv_changed and now_version is not None:
        if _dismissed_for(conn, job_id, now_version.id):
            view.cv_changed = False   # "Not now" was clicked for exactly this Master CV version
        else:
            now_facts = FactSet(facts=now_version.facts)
            diff = fact_diff(facts, now_facts)
            view.cv_changes = describe(diff, facts, now_facts)
    view.requirements = reply.requirements
    view.injection_flags = reply.injection_flags
    tailored = latest_tailored_cv(conn, analysis.id)
    view.tailored = refresh_checks(conn, refresh_originals(conn, tailored), facts) if tailored else None
    if diff is not None and view.tailored is not None:
        used = {key for line in view.tailored.lines for key in line.fact_ids}
        view.cv_changes_touch_cv = diff.touches(used)
    if view.tailored is not None and view.export is not None:
        # Which CV line each bullet cut to fit two pages came from, so the screen can offer "Keep this".
        shown = [(line.id, final_text(line)) for line in view.tailored.lines]
        view.export.cut_line_ids = [
            next((line_id for line_id, text in shown if text and (cut == text or cut in text)), None)
            for cut in view.export.cut]
    if view.tailored is not None:
        view.checklist = build_checklist(view.tailored, facts, job.title or reply.job.title, job.raw_text,
                                         view.own_headline, view.export)
        view.left_out = left_out(view.tailored, facts, tailoring_rules().built["verb_starts"])
        by_key = facts.approved().by_key()
        for line in view.tailored.lines:
            owner = owner_of(line.fact_ids, by_key, ("project",)) if line.section == "projects" else None
            if owner and all(p["key"] != owner.key for p in view.cv_projects):
                view.cv_projects.append({"key": owner.key, "name": owner.name})
    view.best_projects = _best_projects(reply, facts)
    if reply.outreach.note_draft.strip():
        every_fact = [fact.key for fact in facts.approved().facts]
        view.outreach = OutreachView(
            contact_type=reply.outreach.contact_type,
            linkedin_search=reply.outreach.linkedin_search,
            note=reply.outreach.note_draft.strip(),
            check=FactChecker(facts).check(reply.outreach.note_draft, every_fact, names_from=job.raw_text),
        )
    if reply.cover_note.strip():
        every_fact = [fact.key for fact in facts.approved().facts]
        view.cover_note = OutreachView(
            contact_type="", linkedin_search="", note=reply.cover_note.strip(),
            check=FactChecker(facts).check(reply.cover_note, every_fact, names_from=job.raw_text),
        )
    # Two questions at most: with more, people stop answering any of them.
    view.questions = open_questions(conn, reply.ask_user)[:MAX_QUESTIONS]
    return view


class JobListItem(BaseModel):
    """One row of the Jobs rail: the job plus its latest score, if analysed."""
    job: Job
    score: int | None
    verdict: str | None
    follow_up_due: bool = False
    closes_in_days: int | None = None  # only for jobs not applied for yet
    title_guess: str | None = None     # first title-like line of the advert; only while title is empty


def job_list(conn: sqlite3.Connection) -> list[JobListItem]:
    # The newest score for each job, from its newest finished analysis.
    rows = conn.execute(
        """
        SELECT a.job_id, s.total, s.verdict
        FROM scores s JOIN analyses a ON a.id = s.analysis_id
        WHERE s.id IN (SELECT MAX(s2.id) FROM scores s2 JOIN analyses a2 ON a2.id = s2.analysis_id
                       GROUP BY a2.job_id)
        """
    ).fetchall()
    latest = {row["job_id"]: (row["total"], row["verdict"]) for row in rows}
    items = []
    for job in list_jobs(conn):
        total, verdict = latest.get(job.id, (None, None))
        items.append(JobListItem(
            job=job,
            score=round(total) if total is not None else None,
            verdict=verdict,
            follow_up_due=follow_up_due(job),
            closes_in_days=closes_in_days(job) if job.status == "saved" else None,
            title_guess=None if job.title else guess_title(job.raw_text),
        ))

    # Jobs still to apply for come first, newest posting at the top (a job with no
    # posting date counts from when it was pasted); applied and skipped jobs go to the bottom.
    def order(item: JobListItem) -> tuple[bool, str]:
        return (item.job.status != "saved", item.job.date_posted or item.job.created_at[:10])

    items.sort(key=lambda item: item.job.id, reverse=True)       # tie-break: most recently pasted first
    items.sort(key=lambda item: order(item)[1], reverse=True)     # newest posting first
    items.sort(key=lambda item: order(item)[0])                  # not to-do last (sort is stable)
    return items
