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
import statistics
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


def silent_since(job: Job, on: date | None = None) -> date | None:
    """The day the agency's stated silence window ended, if it has and the job is still just Applied."""
    if job.status != "applied" or not job.silence_until:
        return None
    end = date.fromisoformat(job.silence_until)
    return end if end <= (on or today()) else None


def follow_up_due(job: Job, on: date | None = None) -> bool:
    # An agency that says silence means no gets no follow-up message: Home suggests closing the job instead.
    if job.silence_until:
        return False
    return job.status == "applied" and job.follow_up_on is not None and date.fromisoformat(job.follow_up_on) <= (on or today())


def closes_in_days(job: Job, on: date | None = None) -> int | None:
    if not job.closing_date:
        return None
    return (date.fromisoformat(job.closing_date) - (on or today())).days


# ---- changing a job ---------------------------------------------------------------
def set_status(conn: sqlite3.Connection, job_id: int, new: Status, restore_follow_up_on: str | None = None) -> Job:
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
    # Undoing a move back to Applied puts the follow-up date back the way it was.
    if new == "applied" and follow_up is None and restore_follow_up_on:
        try:
            follow_up = date.fromisoformat(restore_follow_up_on).isoformat()
        except ValueError:
            raise TrackingError("That follow-up date isn't a date.") from None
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


class SilentJob(BaseModel):
    job_id: int
    title: str | None
    company: str | None
    since: str          # the day their window ended


class Summary(BaseModel):
    week_start: str  # Monday
    applied_this_week: int
    weekly_goal: int
    to_do: int  # saved, not applied or skipped
    closing_soon: int  # to-do jobs closing within 3 days
    follow_ups: list[FollowUp]  # due today or earlier, oldest first
    silent: list[SilentJob] = []  # their own window for "no reply means no" has passed: suggest closing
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
        silent=[SilentJob(job_id=j.id, title=j.title, company=j.company, since=d.isoformat())
                for j in jobs if (d := silent_since(j, now)) is not None],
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


# ---- Stats and "Where am I stuck?" -------------------------------------------------------

RESPONDED = ("replied", "interview", "offer", "rejected")   # they answered, one way or another


class WeekCount(BaseModel):
    week_start: str
    applications: int


class GroupStats(BaseModel):
    label: str
    applications: int
    known: int            # applications with a known outcome (answered, or silent long enough)
    replies: int
    interviews: int
    reply_rate: float | None   # None until the group has enough known outcomes to mean anything
    enough: bool


class Advice(BaseModel):
    title: str
    detail: str
    numbers: list[str]     # the figures behind it


class Stats(BaseModel):
    applied_total: int
    waiting: int           # applied recently: still within the silence window
    no_response: int
    replies: int
    interviews: int
    offers: int
    known_outcomes: int
    outcomes_needed: int   # more known outcomes needed before the check says anything (0 = enough)
    reply_rate: float | None
    interview_rate: float | None    # interviews / replies
    weeks: list[WeekCount]          # applications per week, oldest first
    by_source: list[GroupStats]
    by_cv_version: list[GroupStats]
    advice: Advice | None
    thresholds: dict[str, float]    # shown next to the advice
    # The 3-minute test: your own time from paste to sent, over the applications that can be measured.
    jobs_measured: int = 0
    median_attention_seconds: int | None = None   # None until enough jobs are measured
    under_target: int = 0
    attention_target_seconds: int = 180
    attention_jobs_needed: int = 0                # more applications needed before a time is shown


def attention_seconds(created: datetime, applied: datetime, points: list[datetime],
                      claude: list[tuple[datetime, datetime]], idle_gap: timedelta) -> int:
    """Your own time on one job, in seconds: paste to Mark applied, without Claude's time or long idle gaps.

    `points` are the times you did something (events). Claude's start and finish are added as points,
    so every stretch between two points either lies inside a Claude run (not yours) or is a gap you were
    there for, unless it is longer than `idle_gap` (you walked away).
    """
    runs = [(max(a, created), min(b, applied)) for a, b in claude if b > created and a < applied and b > a]
    marks = sorted({created, applied, *[t for t in points if created <= t <= applied], *[t for run in runs for t in run]})
    total = timedelta()
    for before, after in zip(marks, marks[1:]):
        if any(a <= before and after <= b for a, b in runs):
            continue          # Claude was working
        if after - before > idle_gap:
            continue          # you were away
        total += after - before
    return int(total.total_seconds())


def attention_times(conn: sqlite3.Connection, idle_gap_minutes: int = 10) -> list[int]:
    """Seconds of your own time for every applied job whose whole story is known (not imported ones)."""
    def when(text: str) -> datetime:
        return datetime.fromisoformat(text)

    results = []
    for job in list_jobs(conn):
        events = conn.execute("SELECT type, at, undone_at FROM events WHERE job_id = ? ORDER BY id", (job.id,)).fetchall()
        if any(e["type"] == "imported" for e in events):
            continue
        applied = [when(e["at"]) for e in events if e["type"] == "applied" and e["undone_at"] is None]
        if not applied:
            continue
        runs = [(when(r["started_at"]), when(r["finished_at"])) for r in conn.execute(
            "SELECT started_at, finished_at FROM analyses WHERE job_id = ? AND started_at IS NOT NULL AND finished_at IS NOT NULL",
            (job.id,))]
        points = [when(e["at"]) for e in events if e["undone_at"] is None]
        results.append(attention_seconds(when(job.created_at), applied[-1], points, runs, timedelta(minutes=idle_gap_minutes)))
    return results


def _rate(part: int, whole: int) -> float | None:
    return round(part / whole, 3) if whole else None


def _group(label: str, rows: list[dict], minimum: int) -> GroupStats:
    known = [r for r in rows if r["known"]]
    replies = sum(1 for r in known if r["responded"])
    return GroupStats(
        label=label, applications=len(rows), known=len(known), replies=replies,
        interviews=sum(1 for r in known if r["interview"]),
        reply_rate=_rate(replies, len(known)) if len(known) >= minimum else None, enough=len(known) >= minimum,
    )


def stats(conn: sqlite3.Connection, on: date | None = None) -> Stats:
    """Everything on the Stats screen, calculated from your jobs. No Claude call."""
    from .config import insight_config, scoring_config
    from .jobview import job_list

    now = on or today()
    config = insight_config()
    silence, minimum = config.outcomes["silence_days"], config.outcomes["min_group_outcomes"]
    verdict_rules = scoring_config().verdict

    version_of = {}
    for row in conn.execute("SELECT job_id, fact_version_id FROM analyses WHERE status = 'done' ORDER BY id"):
        version_of[row["job_id"]] = row["fact_version_id"]   # the newest finished analysis wins

    rows: list[dict] = []
    for item in job_list(conn):
        job = item.job
        if job.status not in AFTER_APPLYING or job.status == "withdrawn":
            continue   # not applied, or pulled out: not an outcome either way
        applied = applied_on(job)
        silent = job.status == "no_reply" or (
            job.status == "applied" and applied is not None and (now - applied).days >= silence)
        responded = job.status in RESPONDED
        rows.append({
            "job": job, "applied": applied, "score": item.score, "responded": responded,
            "known": responded or silent, "waiting": job.status == "applied" and not silent,
            "interview": job.status in ("interview", "offer"), "offer": job.status == "offer",
            "version": version_of.get(job.id),
        })

    known = [r for r in rows if r["known"]]
    replies = sum(1 for r in known if r["responded"])
    interviews = sum(1 for r in known if r["interview"])
    offers = sum(1 for r in known if r["offer"])
    needed = max(config.outcomes["min_known_outcomes"] - len(known), 0)

    monday = now - timedelta(days=now.weekday())
    weeks = [WeekCount(week_start=(monday - timedelta(weeks=back)).isoformat(),
                       applications=sum(1 for r in rows if r["applied"] and monday - timedelta(weeks=back) <= r["applied"] < monday - timedelta(weeks=back - 1)))
             for back in range(7, -1, -1)]

    sources = sorted({(r["job"].source or "unknown") for r in rows})
    versions = sorted({r["version"] for r in rows if r["version"] is not None})
    advice = None if needed else _advice(known, replies, interviews, offers, config.stuck,
                                          verdict_rules.apply_at, verdict_rules.apply_with_changes_at)
    attention = config.attention
    seconds = sorted(attention_times(conn, attention["idle_gap_minutes"]))
    target = attention["target_minutes"] * 60
    enough = len(seconds) >= attention["min_jobs"]
    return Stats(
        jobs_measured=len(seconds),
        median_attention_seconds=int(statistics.median(seconds)) if enough else None,
        under_target=sum(1 for t in seconds if t < target),
        attention_target_seconds=target,
        attention_jobs_needed=0 if enough else attention["min_jobs"] - len(seconds),
        applied_total=len(rows), waiting=sum(1 for r in rows if r["waiting"]),
        no_response=len(known) - replies, replies=replies, interviews=interviews, offers=offers,
        known_outcomes=len(known), outcomes_needed=needed,
        reply_rate=_rate(replies, len(known)), interview_rate=_rate(interviews, replies), weeks=weeks,
        by_source=[_group(s, [r for r in rows if (r["job"].source or "unknown") == s], minimum) for s in sources],
        by_cv_version=[_group(f"Master CV v{v}", [r for r in rows if r["version"] == v], minimum) for v in versions],
        advice=advice, thresholds={**config.stuck, **{k: float(v) for k, v in {**config.outcomes, **attention}.items()}},
    )


def _advice(known: list[dict], replies: int, interviews: int, offers: int, t: dict[str, float],
            high_at: int, low_below: int) -> Advice:
    """One thing to change next, from simple rules (the thresholds are in config/insight.toml)."""
    reply_rate = replies / len(known)
    scored = [r["score"] for r in known if r["score"] is not None]
    high = sum(1 for s in scored if s >= high_at) / len(scored) if scored else 0.0
    low = sum(1 for s in scored if s < low_below) / len(scored) if scored else 0.0
    numbers = [f"{replies} replies from {len(known)} applications with a known outcome ({round(reply_rate * 100)}%)"]

    if reply_rate < t["few_replies_below"]:
        if scored and low >= t["mostly_share"]:
            return Advice(title="You may be aiming at the wrong roles",
                          detail="Few replies, and most of these applications scored low. Apply to jobs that score higher.",
                          numbers=numbers + [f"{round(low * 100)}% of scored applications were below {low_below}"])
        if scored and high >= t["mostly_share"]:
            return Advice(title="The roles fit; work on getting seen",
                          detail="Few replies even though most scores were high. Improve the CV, apply sooner after a job is posted, or message people directly.",
                          numbers=numbers + [f"{round(high * 100)}% of scored applications were {high_at} or more"])
        return Advice(title="Few replies so far", detail="Your scores are mixed, so no single cause stands out. Aim for higher-scoring jobs and apply early.",
                      numbers=numbers)
    if replies and interviews / replies < t["few_interviews_below"]:
        return Advice(title="Replies come, interviews don't",
                      detail="Practise your pitch and your screening answers: the Answers drawer is a good place to write them.",
                      numbers=numbers + [f"{interviews} interviews from {replies} replies"])
    if interviews >= t["min_interviews_for_offers"] and offers == 0:
        return Advice(title="Interviews, but no offers yet",
                      detail="Practise technical and project questions. Each job's Projects to talk about has a short pitch to rehearse.",
                      numbers=numbers + [f"{interviews} interviews, 0 offers"])
    return Advice(title="Nothing stands out", detail="Your numbers look healthy. Keep going.", numbers=numbers)