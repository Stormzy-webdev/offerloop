"""Insights across all your jobs, computed in code from saved analyses (no Claude call)."""

from __future__ import annotations

import sqlite3

from pydantic import BaseModel

from .analyses import latest_for_job
from .cv.facts import FactSet, current_version
from .domain.factcheck import build_vocabulary, find_terms
from .jobs import list_jobs

TOP = 10
# Location or years of experience aren't skills you can add to a CV.
SKILL_CATEGORIES = ("must", "nice", "duty")


class GapCount(BaseModel):
    name: str            # how the advert wrote it (the shortest spelling seen)
    jobs: int            # in how many jobs
    must_jobs: int       # in how many of those it was a must-have


def skill_gaps(conn: sqlite3.Connection) -> list[GapCount]:
    """Requirements you couldn't show (real gaps and partial matches), grouped by technology.

    "TypeScript", "typescript" and "TypeScript (strict)" count together because they
    share one known term. Anything without a known term is grouped by its own words.
    A job counts once per group, from its latest finished analysis.
    """
    version = current_version(conn)
    vocab = build_vocabulary(FactSet(facts=version.facts).approved() if version else FactSet(facts=[]))
    groups: dict[str, dict] = {}
    for job in list_jobs(conn):
        analysis = latest_for_job(conn, job.id)
        if analysis is None or analysis.status != "done" or analysis.reply is None:
            continue
        for req in analysis.reply.requirements:
            if req.category not in SKILL_CATEGORIES or not (req.gap_type == "real_gap" or req.status == "partial"):
                continue
            terms, _ = find_terms(req.text, vocab, in_line=False)
            for key in (terms or {req.text.strip().lower()}):
                group = groups.setdefault(key, {"names": [], "jobs": set(), "must": set()})
                group["names"].append(req.text.strip())
                group["jobs"].add(job.id)
                if req.category == "must":
                    group["must"].add(job.id)

    ranked = sorted(groups.values(), key=lambda g: (-len(g["jobs"]), -len(g["must"]), min(g["names"], key=len)))
    return [GapCount(name=min(g["names"], key=len), jobs=len(g["jobs"]), must_jobs=len(g["must"])) for g in ranked[:TOP]]
