"""Analysis records: requesting one, the cache, and storing results.

Flow for "Analyse" on a job:
1. Work out the cache key (normalised job text + master CV version +
   prompt version + schema version).
2. If a finished analysis with that key exists, copy its reply: no Claude call.
3. Otherwise create a 'queued' row; the worker (worker.py) runs it.
"""

from __future__ import annotations

import hashlib
import json
import sqlite3
from datetime import datetime, timezone
from typing import Literal

from pydantic import BaseModel, ValidationError

from .ai.engine import AIError
from .ai.prompt import PROMPT_VERSION
from .ai.schema import SCHEMA_VERSION, AnalysisReply
from .cv.facts import current_version
from .domain.normalise import text_hash

Status = Literal["queued", "running", "done", "failed", "cancelled"]
# What "Analyse" did: started a new call, reused a cached reply, or found
# one already waiting or running for this job (a double click).
Outcome = Literal["queued", "cached", "already_pending"]


class Analysis(BaseModel):
    id: int
    job_id: int
    status: Status
    engine: str
    model: str | None
    fact_version_id: int
    prompt_version: str
    schema_version: str
    error_kind: str | None
    error_text: str | None
    queued_at: str
    started_at: str | None
    finished_at: str | None
    reply: AnalysisReply | None = None


class NoFactsError(Exception):
    pass


def now_utc() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def cache_key(job_text: str, fact_version_id: int) -> str:
    parts = f"{text_hash(job_text)}|cv{fact_version_id}|p{PROMPT_VERSION}|s{SCHEMA_VERSION}"
    return hashlib.sha256(parts.encode()).hexdigest()


def validate_reply(data: object) -> AnalysisReply:
    """Check a reply against the schema; raise AIError(invalid_reply) with a readable reason."""
    try:
        return AnalysisReply.model_validate(data)
    except ValidationError as error:
        first = error.errors()[0]
        where = ".".join(str(p) for p in first["loc"])
        raise AIError(
            "invalid_reply",
            f"The reply didn't match the expected format ({error.error_count()} problems; first: {where}: {first['msg']}).",
            raw_output=json.dumps(data)[:20000] if not isinstance(data, str) else data,
        ) from None


def _row_to_analysis(row: sqlite3.Row) -> Analysis:
    data = {k: row[k] for k in Analysis.model_fields if k != "reply"}
    reply = AnalysisReply.model_validate_json(row["reply_json"]) if row["reply_json"] else None
    return Analysis(**data, reply=reply)


def get_analysis(conn: sqlite3.Connection, analysis_id: int) -> Analysis | None:
    row = conn.execute("SELECT * FROM analyses WHERE id = ?", (analysis_id,)).fetchone()
    return _row_to_analysis(row) if row else None


def latest_for_job(conn: sqlite3.Connection, job_id: int) -> Analysis | None:
    row = conn.execute("SELECT * FROM analyses WHERE job_id = ? ORDER BY id DESC LIMIT 1", (job_id,)).fetchone()
    return _row_to_analysis(row) if row else None


def active_analyses(conn: sqlite3.Connection) -> list[Analysis]:
    rows = conn.execute("SELECT * FROM analyses WHERE status IN ('queued', 'running') ORDER BY id").fetchall()
    return [_row_to_analysis(r) for r in rows]


def request_analysis(conn: sqlite3.Connection, job_id: int, job_text: str, model: str) -> tuple[Analysis, Outcome]:
    """Create the analysis for a job, or reuse a cached or pending one."""
    version = current_version(conn)
    if version is None:
        raise NoFactsError("Add your master CV facts before analysing a job.")

    pending = conn.execute(
        "SELECT * FROM analyses WHERE job_id = ? AND status IN ('queued', 'running')", (job_id,)
    ).fetchone()
    if pending:
        return _row_to_analysis(pending), "already_pending"

    key = cache_key(job_text, version.id)
    cached = conn.execute(
        "SELECT reply_json, model FROM analyses WHERE cache_key = ? AND status = 'done' ORDER BY id DESC LIMIT 1",
        (key,),
    ).fetchone()
    stamp = now_utc()
    if cached:
        cursor = conn.execute(
            """INSERT INTO analyses (job_id, cache_key, prompt_version, schema_version, fact_version_id, engine,
               model, status, reply_json, queued_at, started_at, finished_at)
               VALUES (?, ?, ?, ?, ?, 'cache', ?, 'done', ?, ?, ?, ?)""",
            (job_id, key, PROMPT_VERSION, SCHEMA_VERSION, version.id, cached["model"], cached["reply_json"], stamp, stamp, stamp),
        )
        conn.commit()
        return get_analysis(conn, int(cursor.lastrowid or 0)), "cached"  # type: ignore[return-value]

    cursor = conn.execute(
        """INSERT INTO analyses (job_id, cache_key, prompt_version, schema_version, fact_version_id, engine,
           model, status, queued_at) VALUES (?, ?, ?, ?, ?, 'claude_code', ?, 'queued', ?)""",
        (job_id, key, PROMPT_VERSION, SCHEMA_VERSION, version.id, model, stamp),
    )
    conn.commit()
    return get_analysis(conn, int(cursor.lastrowid or 0)), "queued"  # type: ignore[return-value]


def save_manual_reply(conn: sqlite3.Connection, job_id: int, job_text: str, reply: AnalysisReply) -> Analysis:
    """Store a reply pasted in through ManualEngine (already validated)."""
    version = current_version(conn)
    if version is None:
        raise NoFactsError("Add your master CV facts before analysing a job.")
    stamp = now_utc()
    cursor = conn.execute(
        """INSERT INTO analyses (job_id, cache_key, prompt_version, schema_version, fact_version_id, engine,
           status, reply_json, queued_at, started_at, finished_at)
           VALUES (?, ?, ?, ?, ?, 'manual', 'done', ?, ?, ?, ?)""",
        (job_id, cache_key(job_text, version.id), PROMPT_VERSION, SCHEMA_VERSION, version.id,
         reply.model_dump_json(), stamp, stamp, stamp),
    )
    conn.commit()
    return get_analysis(conn, int(cursor.lastrowid or 0))  # type: ignore[return-value]


def mark_running(conn: sqlite3.Connection, analysis_id: int) -> None:
    conn.execute("UPDATE analyses SET status = 'running', started_at = ? WHERE id = ?", (now_utc(), analysis_id))
    conn.commit()


def store_reply(conn: sqlite3.Connection, analysis_id: int, reply: AnalysisReply, raw_output: str) -> None:
    """Save a valid reply. The status stays 'running' until its results are built (see mark_done)."""
    conn.execute("UPDATE analyses SET reply_json = ?, raw_output = ? WHERE id = ?",
                 (reply.model_dump_json(), raw_output, analysis_id))
    conn.commit()


def mark_done(conn: sqlite3.Connection, analysis_id: int) -> None:
    """Only called once the score and tailored CV exist, so a screen that sees
    'done' always finds the results too."""
    conn.execute("UPDATE analyses SET status = 'done', finished_at = ? WHERE id = ?", (now_utc(), analysis_id))
    conn.commit()


def mark_failed(conn: sqlite3.Connection, analysis_id: int, error: AIError) -> None:
    status = "cancelled" if error.kind == "cancelled" else "failed"
    conn.execute(
        "UPDATE analyses SET status = ?, error_kind = ?, error_text = ?, raw_output = ?, finished_at = ? WHERE id = ?",
        (status, error.kind, error.message, error.raw_output or None, now_utc(), analysis_id),
    )
    conn.commit()


def fail_leftovers(conn: sqlite3.Connection) -> int:
    """At startup: analyses left queued/running by a previous run are marked failed.

    They are NOT re-run automatically: Claude is only ever called right
    after a click, never by itself.
    """
    cursor = conn.execute(
        """UPDATE analyses SET status = 'failed', error_kind = 'failed',
           error_text = 'Offerloop closed before this analysis finished. Click Analyse to run it again.',
           finished_at = ? WHERE status IN ('queued', 'running')""",
        (now_utc(),),
    )
    conn.commit()
    return cursor.rowcount
