"""The tailored-CV rules checklist: does the wording that will go in the PDF follow your rules?

These advise, they never block (the fact check blocks). They run on the FINAL text
of each line (what the PDF will use, which follows your Accept / Keep decisions),
so the chip updates as you review. Thresholds and word lists are in config/tailoring.toml.
"""

from __future__ import annotations

import re

from pydantic import BaseModel

from ..config import tailoring_rules
from ..cv.facts import Fact, FactSet
from ..tailoring import TailoredCV, final_headline, final_text
from .factcheck import build_vocabulary, find_numbers, find_terms


class RuleResult(BaseModel):
    id: str
    label: str
    ok: bool
    detail: str = ""   # what to fix when not ok


def _words(text: str) -> int:
    return len(text.split())


def _owner_job(line_fact_ids: list[str], facts: dict[str, Fact]) -> Fact | None:
    """The job a bullet belongs to (walks up parents), or None for a line that isn't about a job."""
    for key in line_fact_ids:
        fact = facts.get(key)
        while fact is not None and fact.kind != "job":
            fact = facts.get(fact.parent or "")
        if fact is not None:
            return fact
    return None


def _has_build_verb(text: str, starts: list[str]) -> bool:
    lowered = " " + text.lower()
    return any(re.search(rf"(?<![a-z]){re.escape(start)}", lowered) for start in starts)


def check_rules(cv: TailoredCV, facts: FactSet, job_title: str, advert_text: str, own_headline: str) -> list[RuleResult]:
    rules = tailoring_rules()
    by_key = facts.approved().by_key()
    vocab = build_vocabulary(facts.approved())
    headline = final_headline(cv, own_headline)
    lines = [(line, final_text(line)) for line in cv.lines]
    results: list[RuleResult] = []

    def add(rule_id: str, label: str, ok: bool, detail: str = "") -> None:
        results.append(RuleResult(id=rule_id, label=label, ok=ok, detail="" if ok else detail))

    # 1. Headline = the advert's title (every real word of it).
    title_words = [w for w in re.findall(r"[A-Za-z][A-Za-z+#.]*", job_title) if len(w) >= 3]
    missing = [w for w in title_words if w.lower() not in headline.lower()]
    add("headline_title", "Headline uses the advert's job title", not missing,
        f"Your headline doesn't use the advert's title '{job_title}'. Accept the suggested headline, or edit your own.")

    # 2. ...followed by 2 or 3 skills you have.
    title_terms, _ = find_terms(job_title, vocab, in_line=False)
    head_terms, _ = find_terms(headline, vocab, in_line=False)
    skills = len(head_terms - title_terms)
    lo, hi = rules.headline["min_skills"], rules.headline["max_skills"]
    add("headline_skills", f"Headline names {lo}-{hi} of your skills", lo <= skills <= hi,
        f"The headline names {skills} of your skills; the rule is {lo} to {hi}.")

    # 3. Profile of 2-3 lines.
    profile = " ".join(text for line, text in lines if line.section == "profile" and text)
    lo, hi = rules.profile["min_words"], rules.profile["max_words"]
    add("profile_length", "Profile is 2-3 lines", lo <= _words(profile) <= hi,
        f"The profile is {_words(profile)} words; 2-3 lines is about {lo} to {hi}.")

    # 4. A short skills list for junior roles.
    junior = any(word in job_title.lower() for word in rules.junior["title_words"])
    groups = sum(1 for line, text in lines if line.section == "skills" and text)
    most = rules.junior["max_skill_groups"]
    add("skills_short", "Skills list is short for a junior role", not junior or groups <= most,
        f"This is a junior role but the CV lists {groups} skill groups. Keep at most {most}.")

    # 5. Every job shows something you built (when your facts for that job include one).
    starts = rules.built["verb_starts"]
    jobs_in_cv: dict[str, Fact] = {}
    shows_build: set[str] = set()
    for line, text in lines:
        if line.section != "experience" or not text:
            continue
        job = _owner_job(line.fact_ids, by_key)
        if job is None:
            continue
        jobs_in_cv[job.key] = job
        if _has_build_verb(text, starts):
            shows_build.add(job.key)
    lacking = []
    for key, job in jobs_in_cv.items():
        can_show = any(f.kind == "bullet" and f.parent == key and _has_build_verb(f.text, starts) for f in by_key.values())
        if can_show and key not in shows_build:
            lacking.append(f"{job.title} at {job.employer}" if job.employer else job.title)
    add("built_per_job", "Every job shows something you built", not lacking,
        "No built-or-coded bullet for: " + "; ".join(lacking) + ". Your facts have one for each.")

    # 6. Numbers survive rewording.
    dropped = []
    for line, text in lines:
        if text is None or text == line.original_text:
            continue
        gone = find_numbers(line.original_text) - find_numbers(text)
        if gone:
            dropped.append(f"'{text[:40]}…' lost {', '.join(sorted(gone))}")
    add("numbers_kept", "Numbers are kept when reworded", not dropped, "; ".join(dropped))

    # 7. One voice: CV lines don't switch into "I" or "my" (the rest of the CV has no first person).
    first_person = [text for line, text in lines
                     if text and line.section in ("profile", "experience", "projects")
                     and re.search(r"\b(I|I'm|I've|my|me)\b", text)]
    add("one_voice", "No \"I\" or \"my\" in the profile and bullets", not first_person,
        "Switches into first person: " + "; ".join(f"'{t[:50]}…'" for t in first_person[:3]) + ". Edit it to match the rest.")

    # 8. AI-assisted development in the advert -> Claude Code on the CV.
    advert = advert_text.lower()
    wants_ai = any(word in advert for word in rules.ai_dev["advert_words"])
    phrase = rules.ai_dev["cv_phrase"]
    on_cv = phrase in headline.lower() or any(text and phrase in text.lower() for _, text in lines)
    add("ai_dev", "Mentions Claude Code when the advert asks for AI tools", not wants_ai or on_cv,
        "The advert mentions AI-assisted development. Add a Claude Code fact to your Master CV so it can be used.")
    return results
