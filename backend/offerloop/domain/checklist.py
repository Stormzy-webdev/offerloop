"""The "Before you send" checklist: every check on a tailored CV, in one list.

It replaces three separate warnings that used to disagree: the Rules chip (advice), the
"CV rules still broken" notice (hard rules) and the scattered blocked and readability
messages. Each rule has ONE id and appears once.

It judges the CV AS IT STANDS: the wording the PDF would print if you made it now
(unreviewed suggestions and blocked lines use your facts' own words). When a rule fails
as it stands but would pass if you accepted the pending suggestions, the item says so and
offers that as its fix.

Severity:
- fix   breaks one of the hard rules in CLAUDE.md ("CV tailoring rules")
- check the fact check blocked something, a number was lost, or the PDF may read badly
- tip   advice only

The hard rules themselves live in domain/cvrules.py (which Claude's reply is also checked
against, for the one retry). Thresholds and word lists are in config/tailoring.toml.
Nothing here calls Claude.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Literal

from pydantic import BaseModel

from ..config import tailoring_rules, weak_evidence_words
from ..cv.facts import Fact, FactSet
from ..tailoring import CVLine, TailoredCV, final_text
from .cvrules import check_cv_detailed, items_from_tailored
from .factcheck import build_vocabulary, fact_text, find_numbers, find_terms
from .title_clean import clean_title

Severity = Literal["fix", "check", "tip"]

# Every rule, in the order the checklist lists them: id -> (severity, title).
RULES: dict[str, tuple[Severity, str]] = {
    "headline_title": ("fix", "Headline starts with the advert's job title"),
    "profile_length": ("fix", "Profile is at most 4 lines"),
    "one_voice": ("fix", "No \"I\" or \"my\" in the profile and bullets"),
    "repeats_heading": ("fix", "Bullets don't repeat their heading, dates or stack"),
    "sub_point": ("fix", "Every bullet stands on its own"),
    "missing_entry": ("fix", "No job or project is missing"),
    "empty_entry": ("fix", "Every job and project has a bullet"),
    "built_per_job": ("fix", "Every job shows something you built"),
    "number_unknown": ("fix", "Every number is in your Master CV"),
    "profile_blocked": ("check", "Profile wasn't blocked by the fact check"),
    "blocked_lines": ("check", "No line blocked by the fact check"),
    "headline_blocked": ("check", "Suggested headline passed the fact check"),
    "numbers_kept": ("check", "Numbers are kept when reworded"),
    "readability": ("check", "The PDF reads cleanly"),
    "unreviewed": ("tip", "Every suggestion reviewed"),
    "weak_evidence": ("check", "No skill sounds stronger than its facts"),
    "headline_repeat": ("check", "Headline doesn't repeat the job title's skills"),
    "headline_skills": ("tip", "Headline names 2 or 3 of your skills"),
    "profile_short": ("tip", "Profile is at least 2 lines"),
    "skills_short": ("tip", "Skills list is short for a junior role"),
    "ai_dev": ("tip", "Mentions Claude Code when the advert asks for AI tools"),
    "page_fill": ("tip", "Page 2 isn't mostly empty"),
}

# Rules that accepting Claude's pending suggestions can fix (the others don't depend on them).
_FIXED_BY_HEADLINE = {"headline_title", "headline_skills"}
_FIXED_BY_LINES = {"profile_length", "one_voice", "repeats_heading", "sub_point", "built_per_job",
                   "number_unknown", "numbers_kept", "profile_short", "skills_short", "ai_dev"}


class CheckItem(BaseModel):
    id: str
    severity: Severity
    title: str
    detail: str = ""          # what is wrong and what to do; empty when passed
    passed: bool
    line_id: str | None = None   # the CV line to look at, when one line is to blame
    # What the screen can do about it with one button: edit_headline, accept_headline, accept_all,
    # add_back:<fact key>, open_line:<line id>, add_source:<line id>:<fact key>, fit_one_page.
    fix: str | None = None


@dataclass
class _Result:
    passed: bool = True
    detail: str = ""
    line_id: str | None = None
    fix: str | None = None


def _line_text(line: CVLine, accept_pending: bool) -> str | None:
    """The wording of one line: as it stands, or as if the pending suggestion were accepted."""
    if accept_pending and line.state == "proposed" and not line.blocked:
        return line.text
    return final_text(line)


def _owner_job(fact_ids: list[str], facts: dict[str, Fact]) -> Fact | None:
    """The job a bullet belongs to (walks up parents), or None for a line that isn't about a job."""
    for key in fact_ids:
        fact = facts.get(key)
        while fact is not None and fact.kind != "job":
            fact = facts.get(fact.parent or "")
        if fact is not None:
            return fact
    return None


def _has_build_verb(text: str, starts: list[str]) -> bool:
    lowered = " " + text.lower()
    return any(re.search(rf"(?<![a-z]){re.escape(start)}", lowered) for start in starts)


def _as_written(term: str, text: str) -> str:
    """A known term's spelling as it appears in the text ("c#" -> "C#"), for messages."""
    match = re.search(re.escape(term), text, flags=re.IGNORECASE)
    return match.group(0) if match else term


def _fact_name(fact: Fact) -> str:
    return fact.name or fact.title or fact.label or (fact.text[:40] + "…" if len(fact.text) > 40 else fact.text) or fact.key


def _hint_fix(line: CVLine) -> str:
    """The best one-click fix for a blocked line: add the fact that says it, or open the line."""
    if line.check.found_in:
        return f"add_source:{line.id}:{line.check.found_in[0].key}"
    return f"open_line:{line.id}"


def _evaluate(cv: TailoredCV, facts: FactSet, job_title: str, advert_text: str, own_headline: str,
              accept_pending: bool) -> dict[str, _Result]:
    """Every CV rule (not the PDF ones) on the CV as it stands, or as if suggestions were accepted."""
    rules = tailoring_rules()
    job_title = clean_title(job_title)   # "- Hybrid" and "(Contract)" aren't part of the role
    by_key = facts.approved().by_key()
    vocab = build_vocabulary(facts.approved())
    items, headline = items_from_tailored(cv, own_headline, facts, accept_pending)
    out = {rule_id: _Result() for rule_id in RULES}

    # The hard rules shared with the retry check (domain/cvrules.py), grouped by rule id.
    # "one_voice" is judged below on every section, not only the profile.
    profile_blocked = [line for line in cv.lines if line.section == "profile" and line.blocked]
    for failure in check_cv_detailed(items, headline, facts, job_title):
        if failure.rule == "one_voice" or (failure.rule == "profile_length" and profile_blocked):
            continue   # a blocked profile falls back to the long original: blame the block, not the length
        result = out[failure.rule]
        result.detail = f"{result.detail} {failure.text}".strip()
        result.passed = False
        result.line_id = result.line_id or failure.line_id or None
        if failure.rule == "headline_title":
            result.fix = "edit_headline"
        elif failure.add_back:
            result.fix = result.fix or f"add_back:{failure.add_back}"
        elif failure.line_id:
            result.fix = result.fix or f"open_line:{failure.line_id}"

    # One voice: no "I" or "my" in the profile or bullets.
    first_person = [i for i in items if i.section in ("profile", "experience", "projects")
                    and re.search(r"\b(I|I'm|I've|I'd|my|me)\b", i.text)]
    if first_person:
        out["one_voice"] = _Result(False, "Switches into first person: " + "; ".join(f"'{i.text[:50]}…'" for i in first_person[:3])
                                   + ". Edit it to match the rest.", first_person[0].line_id or None,
                                   f"open_line:{first_person[0].line_id}" if first_person[0].line_id else None)

    # Every job shows something you built, when your facts for that job include one.
    starts = rules.built["verb_starts"]
    jobs_in_cv: dict[str, Fact] = {}
    shows_build: set[str] = set()
    for item in items:
        if item.section != "experience":
            continue
        job = _owner_job(item.fact_ids, by_key)
        if job is None:
            continue
        jobs_in_cv[job.key] = job
        if _has_build_verb(item.text, starts):
            shows_build.add(job.key)
    lacking, add_back = [], ""
    for key, job in jobs_in_cv.items():
        builder = next((f for f in by_key.values() if f.kind == "bullet" and f.parent == key and _has_build_verb(f.text, starts)), None)
        if builder is not None and key not in shows_build:
            lacking.append(f"{job.title} at {job.employer}" if job.employer else job.title)
            add_back = add_back or builder.key
    if lacking:
        out["built_per_job"] = _Result(False, "No built-or-coded bullet for: " + "; ".join(lacking) + ". Your facts have one for each.",
                                       fix=f"add_back:{add_back}")

    # Headline names 2 or 3 of your skills after the job title.
    title_terms, _ = find_terms(job_title, vocab, in_line=False)
    head_terms, _ = find_terms(headline, vocab, in_line=False)
    skills = len(head_terms - title_terms)
    lo, hi = rules.headline["min_skills"], rules.headline["max_skills"]
    if not lo <= skills <= hi:
        out["headline_skills"] = _Result(False, f"The headline names {skills} of your skills; the rule is {lo} to {hi}.", fix="edit_headline")

    # The headline shouldn't spend its skill slots on what the title already says ("C# Developer – C#, ...").
    at = headline.lower().find(job_title.lower()) if job_title else -1
    if at >= 0:
        after_title, _ = find_terms(headline[at + len(job_title):], vocab, in_line=False)
        repeated = sorted(_as_written(t, headline) for t in after_title & title_terms)
        if repeated:
            out["headline_repeat"] = _Result(False, f"{', '.join(repeated)} is already in the job title. Pick another skill from the advert "
                                             "for the headline.", fix="edit_headline")

    # A skill line that sounds stronger than the facts behind it.
    weak = _weak_evidence(cv, facts, vocab, by_key, accept_pending)
    if weak:
        out["weak_evidence"] = weak

    # Profile: a block explains a long fallback; otherwise too short is only a tip.
    profile_words = sum(len(i.text.split()) for i in items if i.section == "profile")
    if profile_blocked:
        line = profile_blocked[0]
        why = line.check.problems[0].rstrip(".") if line.check.problems else "it claims something your facts don't show"
        out["profile_blocked"] = _Result(False, f"The profile line was blocked by the fact check ({why}), so the PDF uses your original "
                                         "wording for it.", line.id, _hint_fix(line))
    elif profile_words < rules.profile["min_words"]:
        out["profile_short"] = _Result(False, f"The profile is {profile_words} words; 2-3 lines is about {rules.profile['min_words']} or more.")

    # Skills list: short for junior roles.
    junior = any(word in job_title.lower() for word in rules.junior["title_words"])
    groups = sum(1 for i in items if i.section == "skills")
    most = rules.junior["max_skill_groups"]
    if junior and groups > most:
        out["skills_short"] = _Result(False, f"This is a junior role but the CV lists {groups} skill groups. Keep at most {most}.")

    # Numbers survive rewording.
    dropped, dropped_id = [], None
    for line in cv.lines:
        text = _line_text(line, accept_pending)
        if text is None or text == line.original_text:
            continue
        gone = find_numbers(line.original_text) - find_numbers(text)
        if gone:
            dropped.append(f"'{text[:40]}…' lost {', '.join(sorted(gone))}")
            dropped_id = dropped_id or line.id
    if dropped:
        out["numbers_kept"] = _Result(False, "; ".join(dropped), dropped_id, f"open_line:{dropped_id}")

    # AI-assisted development in the advert -> Claude Code on the CV.
    wants_ai = any(word in advert_text.lower() for word in rules.ai_dev["advert_words"])
    phrase = rules.ai_dev["cv_phrase"]
    on_cv = phrase in headline.lower() or any(phrase in i.text.lower() for i in items)
    if wants_ai and not on_cv:
        out["ai_dev"] = _Result(False, "The advert mentions AI-assisted development. Add a Claude Code fact to your Master CV so it can be used.")

    # The fact check.
    blocked = [line for line in cv.lines if line.blocked and line.section != "profile"]
    if blocked:
        n = len(blocked)
        out["blocked_lines"] = _Result(False, f"{n} {'line was' if n == 1 else 'lines were'} blocked by the fact check, so the PDF uses "
                                       "your original wording for them. Edit, add a source, or override each one.", blocked[0].id, _hint_fix(blocked[0]))
    if cv.headline.strip() and cv.headline_state != "rejected" and not cv.headline_check.ok:
        out["headline_blocked"] = _Result(False, "The suggested headline names something your facts don't show, so it can't be used. "
                                          + " ".join(cv.headline_check.problems), fix="edit_headline")

    # Suggestions nobody has decided on yet.
    pending = [line for line in cv.lines if line.state == "proposed" and not line.blocked]
    headline_pending = cv.headline_state == "proposed" and cv.headline_check.ok and cv.headline.strip() not in ("", own_headline.strip())
    if pending or headline_pending:
        count = len(pending) + (1 if headline_pending else 0)
        out["unreviewed"] = _Result(False, f"{count} {'suggestion is' if count == 1 else 'suggestions are'} still to review. "
                                    "Unreviewed lines go into the PDF in your original wording.",
                                    fix="accept_all" if pending else "accept_headline")
    return out


def _weak_evidence(cv: TailoredCV, facts: FactSet, vocab, by_key: dict[str, Fact], accept_pending: bool) -> _Result | None:
    """A skill named in a profile or bullet that no job or project shows you using, or only in a basics-level fact.

    Example: "writing C# in Unity" when C# is in the skills list and a "C# scripting basics" course, but no job
    or project says you wrote it. Every word is in your facts, so the fact check passes it; this only advises.
    """
    weak_words = weak_evidence_words()
    evidence: dict[str, list[Fact]] = {}   # term -> facts that show it in use (not the skills list, not the profile)
    for fact in by_key.values():
        if fact.kind in ("skill", "profile"):
            continue
        terms, _ = find_terms(fact_text(fact), vocab, in_line=False)
        for term in terms:
            evidence.setdefault(term, []).append(fact)

    notes: list[str] = []
    first_line: str | None = None
    for line in cv.lines:
        if line.section in ("skills", "additional", "education"):
            continue
        text = _line_text(line, accept_pending)
        # Your own fact's wording is your own claim; only wording Claude changed can overstate it.
        if text is None or text.strip() == line.original_text.strip():
            continue
        terms, _ = find_terms(text, vocab, in_line=True)
        for term in sorted(terms):
            shown = evidence.get(term, [])
            if any(not weak_words.search(fact_text(f)) for f in shown):
                continue
            if shown:
                names = ", ".join(_fact_name(f) for f in shown[:2])
                term = _as_written(term, text)
                notes.append(f"{term} is only backed by a basics-level fact ({names})")
            else:
                term = _as_written(term, text)
                notes.append(f"{term} is in your skills list, but no job or project shows you using it")
            first_line = first_line or line.id
    if not notes:
        return None
    unique = list(dict.fromkeys(notes))
    return _Result(False, "; ".join(unique[:3]) + ". Check the wording doesn't claim more than that.",
                   first_line, f"open_line:{first_line}" if first_line else None)


def build_checklist(cv: TailoredCV, facts: FactSet, job_title: str, advert_text: str, own_headline: str,
                    export=None) -> list[CheckItem]:
    """The whole checklist for one tailored CV. `export` is the newest PDF made for the job, if any."""
    stands = _evaluate(cv, facts, job_title, advert_text, own_headline, accept_pending=False)
    accepted = _evaluate(cv, facts, job_title, advert_text, own_headline, accept_pending=True)

    # A rule that fails now but passes once the pending suggestions are accepted: say so, and offer that.
    for rule_id, result in stands.items():
        if result.passed or not accepted[rule_id].passed:
            continue
        if rule_id in _FIXED_BY_HEADLINE and cv.headline_state == "proposed" and cv.headline_check.ok:
            result.detail += " Accept the suggested headline to fix this."
            result.fix = "accept_headline"
        elif rule_id in _FIXED_BY_LINES:
            result.detail += " Accepting the suggested changes fixes this."
            result.fix = "accept_all"

    # The last PDF made for this job.
    if export is not None:
        if not export.readability.ok:
            stands["readability"] = _Result(False, "The last PDF may read badly: " + "; ".join(export.readability.problems))
        if export.pages == 2 and export.last_page_fill < 0.5:
            stands["page_fill"] = _Result(False, f"Page 2 is {round(export.last_page_fill * 100)}% full. Fit to one page cuts the least relevant bullets.",
                                          fix="fit_one_page")

    return [CheckItem(id=rule_id, severity=severity, title=title, passed=stands[rule_id].passed,
                      detail=stands[rule_id].detail, line_id=stands[rule_id].line_id, fix=stands[rule_id].fix)
            for rule_id, (severity, title) in RULES.items()]
