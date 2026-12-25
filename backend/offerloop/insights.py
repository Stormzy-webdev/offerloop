"""Insights across all your jobs, computed in code from saved analyses (no Claude call)."""

from __future__ import annotations

import sqlite3

from pydantic import BaseModel

from .analyses import latest_for_job
from .cv.facts import FactSet, current_version
from .domain.factcheck import build_vocabulary, config_names, find_terms
from .jobs import list_jobs

TOP = 10
# Location or years of experience aren't skills you can add to a CV.
SKILL_CATEGORIES = ("must", "nice", "duty")


class GapCount(BaseModel):
    name: str            # the technology, e.g. "Azure"; ones always asked for together share a row
    jobs: int            # in how many jobs
    must_jobs: int       # in how many of those it was a must-have


def skill_gaps(conn: sqlite3.Connection) -> list[GapCount]:
    """Requirements you couldn't show (real gaps and partial matches), grouped by technology.

    "TypeScript", "typescript" and "TypeScript (strict)" count together because they share one
    known term. Requirements that name no known technology (a degree, "teamwork") are left out:
    this list is for things you can learn or build. A job counts once per group, from its latest
    finished analysis.
    """
    version = current_version(conn)
    facts = FactSet(facts=version.facts).approved() if version else FactSet(facts=[])
    vocab = build_vocabulary(facts)
    names = config_names()
    shown = {term for fact in facts.facts for term in find_terms(" ".join([fact.text, *fact.items, *fact.stack]), vocab, in_line=False)[0]}
    groups: dict[str, dict] = {}
    for job in list_jobs(conn):
        analysis = latest_for_job(conn, job.id)
        if analysis is None or analysis.status != "done" or analysis.reply is None:
            continue
        for req in analysis.reply.requirements:
            if req.category not in SKILL_CATEGORIES or not (req.gap_type == "real_gap" or req.status == "partial"):
                continue
            terms = find_terms(req.text, vocab, in_line=False)[0] & names.keys()
            # "C# and JavaScript" partly met, when you show both, doesn't say which one fell short.
            # Count the terms you don't show, or a single one you do (then the advert wants more of it).
            missing = terms - shown
            for key in missing or (terms if len(terms) == 1 else set()):
                group = groups.setdefault(key, {"names": [names[key]], "jobs": set(), "must": set(), "asks": set()})
                group["asks"].add((job.id, req.id))
                group["jobs"].add(job.id)
                if req.category == "must":
                    group["must"].add(job.id)

    # Always named in the same requirement ("Agile/Scrum") are one row, not two.
    merged: dict[frozenset, dict] = {}
    for _, group in sorted(groups.items()):
        same = merged.setdefault(frozenset(group["asks"]), {**group, "names": []})
        same["names"] += group["names"]
    ranked = sorted(merged.values(), key=lambda g: (-len(g["jobs"]), -len(g["must"]), g["names"][0].lower()))
    return [GapCount(name=" / ".join(g["names"][:3]), jobs=len(g["jobs"]), must_jobs=len(g["must"])) for g in ranked[:TOP]]
