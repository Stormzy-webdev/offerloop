"""What happens to a job after it's saved: statuses, follow-ups and the weekly goal.

The life of a job:

    saved ──(Mark applied, needs a PDF: exports.py)──> applied ──> replied / interview / offer
      │                                                       └──> rejected / no_reply
      └──> skipped  (decided not to apply; can be undone back to saved)

Every change is recorded as an event, so the history of each application is
kept. All dates are worked out here in code, in local time.
"""

from __future__ import annotations

import sqlite3
from datetime import date, datetime, timedelta
from typing import Literal

from pydantic import BaseModel

from .events import record_event
from .exports import AFTER_APPLYING as EXPORTS_AFTER_APPLYING
from .jobs import Job, get_job, list_jobs
from .people import messages_since
from .settings import get_settings
from .usage import local_now

Status = Literal["saved", "skipped", "expired", "applied", "replied", "interview", "offer", "rejected", "no_reply", "withdrawn"]

# Statuses a job can only have after it was marked applied. (exports.py uses the same list.)
AFTER_APPLYING: tuple[str, ...] = EXPORTS_AFTER_APPLYING
# They heard back in some way (used for the reply rate).
HEARD_BACK: tuple[str, ...] = ("replied", "interview", "offer", "rejected")
SNOOZE_DAYS = 3
CLOSES_SOON_DAYS = 3


class TrackingError(Exception):
    pass


def today() -> date:
    return local_now().date()


def applied_on(job: Job) -> date | None:
    """The local date the job was marked applied (applied_at is stored in UTC)."""
    if not job.applied_at:
        return None
    return datetime.fromisoformat(job.applied_at).astimezone().date()


def follow_up_due(job: Job, on: date | None = None) -> bool:
    return job.status == "applied" and job.follow_up_on is not None and date.fromisoformat(job.follow_up_on) <= (on or today())


def closes_in_days(job: Job, on: date | None = None) -> int | None:
    if not job.closing_date:
        return None
    return (date.fromisoformat(job.closing_date) - (on or today())).days


# ---- changing a job ---------------------------------------------------------------
def set_status(conn: sqlite3.Connection, job_id: int, new: Status) -> Job:
    job = get_job(conn, job_id)
    if job is None:
        raise TrackingError("Job not found.")
    old = job.status
    if new == old:
        return job
    if new == "applied" and old not in AFTER_APPLYING:
        # Applying goes through Mark applied, which keeps a copy of the CV sent.
        raise TrackingError("Use Mark applied, so Offerloop keeps a copy of the CV you sent.")
    if new in AFTER_APPLYING and old not in AFTER_APPLYING:
        raise TrackingError("Mark the job as applied first.")
    if new in ("saved", "skipped", "expired") and old in AFTER_APPLYING:
        raise TrackingError("This job is already applied for. Use Undo on Mark applied instead.")

    # Once they've answered (or it's over), there's nothing to follow up.
    follow_up = job.follow_up_on if new == "applied" else None
    conn.execute("UPDATE jobs SET status = ?, follow_up_on = ? WHERE id = ?", (new, follow_up, job_id))
    conn.commit()
    record_event(conn, job_id, "status", {"from": old, "to": new})
    return get_job(conn, job_id)  # type: ignore[return-value]


def follow_up(conn: sqlite3.Connection, job_id: int, action: Literal["done", "snooze"]) -> Job:
    """Done: you followed up, so the reminder goes. Snooze: remind again in 3 days."""
    job = get_job(conn, job_id)
    if job is None or job.status != "applied" or job.follow_up_on is None:
        raise TrackingError("There's no follow-up waiting for this job.")
    if action == "done":
        conn.execute("UPDATE jobs SET follow_up_on = NULL WHERE id = ?", (job_id,))
        record_event(conn, job_id, "followed_up", {"was_due": job.follow_up_on})
    else:
        later = (today() + timedelta(days=SNOOZE_DAYS)).isoformat()
        conn.execute("UPDATE jobs SET follow_up_on = ? WHERE id = ?", (later, job_id))
        record_event(conn, job_id, "follow_up_snoozed", {"was_due": job.follow_up_on, "now_due": later})
    conn.commit()
    return get_job(conn, job_id)  # type: ignore[return-value]


# ---- the summary for the home screen -------------------------------------------------
class FollowUp(BaseModel):
    job_id: int
    title: str | None
    company: str | None
    due: str
    applied_on: str | None
    contact_person: str | None = None   # for the copyable follow-up message


class Summary(BaseModel):
    week_start: str  # Monday
    applied_this_week: int
    weekly_goal: int
    to_do: int  # saved, not applied or skipped
    closing_soon: int  # to-do jobs closing within 3 days
    follow_ups: list[FollowUp]  # due today or earlier, oldest first
    applied_total: int
    heard_back: int
    interviews: int  # interview or offer
    messages_this_week: int = 0   # "message sent" logged since Monday (undone ones don't count)
    message_goal: int = 0


def summary(conn: sqlite3.Connection) -> Summary:
    now = today()
    monday = now - timedelta(days=now.weekday())
    jobs = list_jobs(conn)
    applied = [j for j in jobs if j.status in AFTER_APPLYING]
    to_do = [j for j in jobs if j.status == "saved"]
    due = sorted((j for j in jobs if follow_up_due(j, now)), key=lambda j: j.follow_up_on or "")
    return Summary(
        week_start=monday.isoformat(),
        applied_this_week=sum(1 for j in applied if (d := applied_on(j)) is not None and d >= monday),
        weekly_goal=get_settings(conn).weekly_goal_applications,
        to_do=len(to_do),
        closing_soon=sum(1 for j in to_do if (d := closes_in_days(j, now)) is not None and 0 <= d <= CLOSES_SOON_DAYS),
        follow_ups=[
            FollowUp(job_id=j.id, title=j.title, company=j.company, due=j.follow_up_on or "", contact_person=j.contact_person,
                     applied_on=(d.isoformat() if (d := applied_on(j)) else None))
            for j in due
        ],
        applied_total=len(applied),
        heard_back=sum(1 for j in applied if j.status in HEARD_BACK),
        interviews=sum(1 for j in applied if j.status in ("interview", "offer")),
        messages_this_week=messages_since(conn, monday),
        message_goal=get_settings(conn).weekly_goal_messages,
    )
