"""Hard rules for a tailored CV, checked in code (see "CV tailoring rules" in CLAUDE.md).

Run twice:
- on Claude's reply, straight after it arrives: any failure triggers ONE retry, with the
  failures listed for Claude to fix (worker.py);
- on the CV's final wording (your decisions applied), every time the job is shown and
  before the PDF is made, so whatever is still broken is shown to you.

The rules (each failure is one line of plain text):
1. a bullet repeats its own heading, dates or stack (the template prints those already)
2. a job or project from the Master CV is missing
3. a job or project has no real bullet
4. the headline doesn't contain the job title
5. the profile is longer than 4 lines, or uses "I"/"my"
6. a bullet reads as a nested sub-point (one idea per bullet, no sub-bullets)
7. a number in the CV isn't anywhere in the Master CV
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import NamedTuple

from ..config import tailoring_rules
from ..cv.facts import Fact, FactSet
from .factcheck import fact_text, find_numbers
from .heading import owner_of, strip_heading
from .title_clean import clean_title

PROFILE_MAX_WORDS = tailoring_rules().profile["hard_max_words"]   # about 4 lines at the CV's font size
_FIRST_PERSON = re.compile(r"\b(I|I'm|I've|I'd|my|me)\b")


@dataclass
class Item:
    section: str
    text: str
    fact_ids: list[str]
    line_id: str = ""   # the tailored line this came from, so the checklist can point at it


class Failure(NamedTuple):
    """One broken hard rule. `rule` is the id the "Before you send" checklist files it under."""
    rule: str
    text: str
    line_id: str = ""    # the line to open, when one line is to blame
    add_back: str = ""   # a fact key that fixes it when added back (a missing job or project)


def _label(owner: Fact) -> str:
    return owner.name or " · ".join(p for p in (owner.title, owner.employer) if p)


def _short_name(owner: Fact) -> str:
    """"Recipe Box – Meal Planning Assistant" -> "Recipe Box" (the part a bullet would repeat)."""
    return re.split(r"\s+[–—-]\s+|\s*\(", owner.name)[0].strip() if owner.name else ""


def _repeats_heading(text: str, owner: Fact) -> str | None:
    """Why the bullet repeats its heading, dates or stack; None if it doesn't."""
    low = text.lower()
    if owner.kind == "project":
        name = _short_name(owner).lower()
        # A repeated heading is the name used as a heading ("Name: ...", "Name (stack): ...", or the
        # bullet opening with it), not the name appearing inside a sentence ("a booking platform where...").
        if len(name) >= 3 and (re.match(rf"\s*{re.escape(name)}\b", low) or re.search(rf"{re.escape(name)}\s*[:(]", low)):
            return f"opens with its project name ({_short_name(owner)})"
    else:
        title, employer = owner.title.lower(), owner.employer.lower()
        if title and employer and title in low and employer in low:
            return f"repeats its heading ({owner.title}, {owner.employer})"
        if (title and low.startswith(title)) or (employer and low.startswith(employer)):
            return "starts with its heading"
    for date in (owner.start, owner.end):
        if date and re.search(r"\d", date) and len(date) >= 4 and date.lower() in low:
            return f"repeats its dates ({date})"
    stack = {s.lower() for s in owner.stack}
    for group in re.findall(r"\(([^)]*)\)", text):
        listed = [part.strip().lower() for part in group.split(",")]
        if stack and sum(1 for part in listed if part in stack) >= 2:
            return "repeats its stack in brackets"
    if "stack:" in low:
        return "repeats its stack"
    return None


def _is_only_heading(text: str, owner: Fact) -> bool:
    rest = text.lower()
    for name in (owner.name, owner.title, owner.employer):
        if name:
            rest = rest.replace(name.lower(), " ")
    return len(re.findall(r"[a-z]{3,}", rest)) < 2


def check_cv(items: list[Item], headline: str, facts: FactSet, job_title: str) -> list[str]:
    """Every hard-rule failure in this CV, as plain sentences. An empty list means it passes."""
    return [failure.text for failure in check_cv_detailed(items, headline, facts, job_title)]


def check_cv_detailed(items: list[Item], headline: str, facts: FactSet, job_title: str) -> list[Failure]:
    """The same checks as check_cv, each failure tagged with its rule id (see domain/checklist.py)."""
    approved = facts.approved()
    by_key = approved.by_key()
    failures: list[Failure] = []

    # Which job or project each experience/projects line belongs to.
    owned: dict[str, list[Item]] = {}
    for item in items:
        if item.section not in ("experience", "projects"):
            continue
        owner = owner_of(item.fact_ids, by_key)
        if owner is None:
            continue
        owned.setdefault(owner.key, []).append(item)

        # 1. heading, dates or stack repeated in the bullet
        why = _repeats_heading(item.text, owner)
        if why:
            failures.append(Failure("repeats_heading", f"A bullet under {_label(owner)} {why}: \"{item.text[:70]}…\"", item.line_id))

        # 6. a sub-point written as if it sat under its lead bullet
        for key in item.fact_ids:
            fact = by_key.get(key)
            lead = by_key.get(fact.parent or "") if fact else None
            if lead is not None and lead.kind == "bullet" and lead.key not in item.fact_ids:
                lead_words = " ".join(lead.text.split()[:3]).lower()
                if lead_words not in item.text.lower():
                    failures.append(Failure("sub_point", f"A bullet under {_label(owner)} reads as a sub-point of \"{lead.text[:40]}…\": "
                                            "make it a standalone bullet that says what it is about.", item.line_id))
                    break

    # 2. every job and project from the Master CV (that has bullets) is in the CV
    for fact in approved.facts:
        if fact.kind in ("job", "project") and any(f.parent == fact.key for f in approved.facts if f.kind == "bullet"):
            if fact.key not in owned:
                first = next(b for b in approved.facts if b.kind == "bullet" and b.parent == fact.key)
                failures.append(Failure("missing_entry", f"Missing from the CV: {_label(fact)}.", add_back=first.key))

    # 3. every job and project in the CV has at least one real bullet
    for key, lines in owned.items():
        owner = by_key[key]
        if all(_is_only_heading(strip_heading(line.text, owner), owner) for line in lines):
            failures.append(Failure("empty_entry", f"{_label(owner)} has no bullets under its heading."))

    # 4. the headline contains the job title
    wanted = clean_title(job_title)   # without "- Hybrid", "(Contract)" and the like
    if wanted and wanted.lower() not in headline.lower():
        failures.append(Failure("headline_title", f"The headline doesn't contain the job title \"{wanted}\"."))

    # 5. profile: at most 4 lines, one voice
    profile = " ".join(item.text for item in items if item.section == "profile")
    words = len(profile.split())
    if words > PROFILE_MAX_WORDS:
        failures.append(Failure("profile_length", f"The profile is {words} words, more than 4 lines (about {PROFILE_MAX_WORDS} words).",
                                next((i.line_id for i in items if i.section == "profile"), "")))
    if _FIRST_PERSON.search(profile):
        failures.append(Failure("one_voice", "The profile uses \"I\" or \"my\": keep one voice with no first person.",
                                next((i.line_id for i in items if i.section == "profile"), "")))

    # 7. every number is somewhere in the Master CV
    master_numbers = set().union(*(find_numbers(fact_text(f)) for f in approved.facts)) if approved.facts else set()
    for item in items:
        if item.section in ("profile", "experience", "projects"):
            unknown = find_numbers(item.text) - master_numbers
            if unknown:
                failures.append(Failure("number_unknown", f"The number {', '.join(sorted(unknown))} isn't in your Master CV: \"{item.text[:70]}…\"", item.line_id))
    return failures


def items_from_reply(reply, facts: FactSet) -> tuple[list[Item], str]:
    """Claude's proposed CV as it arrived (used to decide on the retry). A repeated heading is
    already removed when the CV is built, so it isn't a reason to ask Claude again."""
    by_key = facts.approved().by_key()
    items = []
    for section in reply.tailored_cv.sections:
        for line in section.items:
            text = line.text
            if section.name in ("experience", "projects"):
                text = strip_heading(text, owner_of(line.fact_ids, by_key))
            items.append(Item(section.name, text, list(line.fact_ids)))
    return items, reply.tailored_cv.headline


def items_from_tailored(cv, own_headline: str, facts: FactSet, accept_pending: bool = False) -> tuple[list[Item], str]:
    """The CV's final wording, which is what the PDF would print now: unreviewed suggestions and blocked
    lines use the facts' own words. With accept_pending, suggestions you haven't decided on count as if
    accepted (the checklist uses that to tell you "accepting the suggestion fixes this"). A repeated
    heading is already removed, as the PDF builder does."""
    from ..tailoring import final_headline, final_text
    by_key = facts.approved().by_key()
    items = []
    for line in cv.lines:
        text = line.text if (accept_pending and line.state == "proposed" and not line.blocked) else final_text(line)
        if not text:
            continue
        if line.section in ("experience", "projects"):
            text = strip_heading(text, owner_of(line.fact_ids, by_key))
        items.append(Item(line.section, text, list(line.fact_ids), line.id))
    pending = accept_pending and cv.headline_state == "proposed" and cv.headline_check.ok and cv.headline.strip()
    return items, (cv.headline.strip() if pending else final_headline(cv, own_headline))


# ---- Repairs code can make without asking Claude again --------------------------------------

SECTION_ORDER = ["profile", "skills", "experience", "projects", "education", "additional"]
ADDED_REASON = "Added from your Master CV: every role and project stays on the CV."


def _has_build(text: str, starts: list[str]) -> bool:
    lowered = " " + text.lower()
    return any(re.search(rf"(?<![a-z]){re.escape(start)}", lowered) for start in starts)


def _descendants(key: str, facts: list[Fact]) -> list[Fact]:
    found, frontier = [], [key]
    while frontier:
        parent = frontier.pop(0)
        for fact in facts:
            if fact.kind == "bullet" and fact.parent == parent:
                found.append(fact)
                frontier.append(fact.key)
    return found


def repair_reply(reply, facts: FactSet):
    """Fill gaps Claude left, from your own facts: a missing job or project, a heading with nothing
    under it, or a job without its coding bullet. Free and exact, so no retry is needed for these.
    Returns a repaired copy of the reply and a note for each repair."""
    from ..ai.schema import TailoredLine, TailoredSection
    from ..config import tailoring_rules

    approved = facts.approved()
    by_key = approved.by_key()
    starts = tailoring_rules().built["verb_starts"]
    repaired = reply.model_copy(deep=True)
    sections = {section.name: section for section in repaired.tailored_cv.sections}

    def section(name: str) -> TailoredSection:
        if name not in sections:
            sections[name] = TailoredSection(name=name, items=[])
            repaired.tailored_cv.sections.append(sections[name])
            repaired.tailored_cv.sections.sort(key=lambda s: SECTION_ORDER.index(s.name))
        return sections[name]

    content: dict[str, list[str]] = {}
    for name in ("experience", "projects"):
        for line in (sections[name].items if name in sections else []):
            owner = owner_of(line.fact_ids, by_key)
            if owner is not None:
                text = strip_heading(line.text, owner)
                if not _is_only_heading(text, owner):
                    content.setdefault(owner.key, []).append(text)

    notes: list[str] = []
    for owner in approved.facts:
        if owner.kind not in ("job", "project"):
            continue
        everything = _descendants(owner.key, approved.facts)
        standalone = [b for b in everything if b.parent == owner.key and not b.text.rstrip().endswith(":")]
        if not everything:
            continue
        have = content.get(owner.key, [])
        add: list[Fact] = []
        if not have:
            add = (standalone or everything)[: 3 if owner.kind == "job" else 2]
        elif owner.kind == "job" and not any(_has_build(text, starts) for text in have):
            builder = next((b for b in everything if _has_build(b.text, starts) and not b.text.rstrip().endswith(":")), None)
            if builder is not None:
                add = [builder]
        for bullet in add:
            section("experience" if owner.kind == "job" else "projects").items.append(TailoredLine(
                fact_ids=[bullet.key], text=bullet.text.strip(), change_type="unchanged", reason=ADDED_REASON))
            repaired.relevance_order.append(bullet.key)
        if add:
            notes.append(f"Added {len(add)} bullet(s) back for {_label(owner)}.")
        if owner.kind == "project" and owner.key not in repaired.project_order:
            repaired.project_order.append(owner.key)
    return repaired, notes


def check_reply(reply, facts: FactSet, job_title: str) -> list[str]:
    """Repair what code can, then list every hard rule the reply still breaks (empty = it passes)."""
    items, headline = items_from_reply(reply, facts)
    return check_cv(items, headline, facts, job_title)