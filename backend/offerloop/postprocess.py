"""What happens when an analysis reply arrives (from Claude, the cache or a paste).

Everything here is code, not AI:
1. fill in the job's details from the reply (never over a hand edit),
2. calculate and store the score with the config version,
3. build the tailored CV lines and fact-check each one,
4. store the questions to ask, skipping ones already answered,
5. log an "analysed" event.
"""

from __future__ import annotations

import sqlite3

from .analyses import get_analysis
from .config import scoring_config
from .cv.facts import FactSet, get_version
from .domain.scoring import contact_chance, score_requirements
from .events import record_event
from .jobs import apply_extraction, get_job
from .questions import store_questions
from .tailoring import create_tailored_cv


def finish_analysis(conn: sqlite3.Connection, analysis_id: int) -> None:
    analysis = get_analysis(conn, analysis_id)
    if analysis is None or analysis.reply is None:
        return
    reply = analysis.reply
    job = get_job(conn, analysis.job_id)
    version = get_version(conn, analysis.fact_version_id)
    assert job is not None and version is not None
    facts = FactSet(facts=version.facts)

    apply_extraction(conn, job, reply.job)

    config = scoring_config()
    score = score_requirements(reply.requirements, config)
    conn.execute(
        """INSERT INTO scores (analysis_id, weights_version, total, parts_json, dealbreaker, verdict, contact_chance)
           VALUES (?, ?, ?, ?, ?, ?, ?)""",
        (analysis_id, score.weights_version, score.total, score.model_dump_json(), int(bool(score.dealbreakers)),
         score.verdict, contact_chance(score, None, False, config)),
    )
    conn.commit()

    create_tailored_cv(conn, job.id, analysis_id, version.id, reply, facts)
    store_questions(conn, reply.ask_user)
    record_event(conn, job.id, "analysed", {"analysis_id": analysis_id, "engine": analysis.engine,
                                            "score": score.total, "verdict": score.verdict})
