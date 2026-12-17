"""What goes on the CV page, before any HTML: sections, entries and bullets.

The layout copies the user's original CV (private/cv-source/), so the
structure always comes from the facts: job titles, employers, dates, project
names, stacks and links are printed exactly as the facts hold them. The
tailored CV only decides the *wording and order* of the profile, skill lines,
bullets and additional lines, and which bullets are included.

Claude's lines are not always shaped the same way (sometimes a job's header
arrives as its own line, sometimes not), which is why headers are never taken
from the lines.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from ..domain.heading import strip_heading
from ..cv.contact import Contact
from ..cv.facts import Fact, FactSet
from ..tailoring import CVLine, TailoredCV, final_text


@dataclass
class Bullet:
    text: str
    fact_key: str                                     # the fact this bullet stands for (used to cut to 2 pages)
    children: list[Bullet] = field(default_factory=list)  # "◦" sub-bullets


@dataclass
class Entry:
    """A job, project or qualification: a bold header line, then bullets."""
    key: str
    heading: str            # "Junior Developer · Lantern Logistics"
    right: str = ""         # dates, or a project's link / note
    right_link: str = ""    # set when `right` is a link
    stack: str = ""         # projects only: "Stack: React, Node.js"
    bullets: list[Bullet] = field(default_factory=list)


@dataclass
class LabelLine:
    """A "• Label: text" line (skills and additional)."""
    label: str
    text: str
    fact_key: str


@dataclass
class CVDocument:
    contact: Contact
    profile: str = ""
    skills: list[LabelLine] = field(default_factory=list)
    experience: list[Entry] = field(default_factory=list)
    projects: list[Entry] = field(default_factory=list)
    education: list[Entry] = field(default_factory=list)
    additional: list[LabelLine] = field(default_factory=list)


def _dates(fact: Fact) -> str:
    if fact.start and fact.end:
        return f"{fact.start} – {fact.end}"
    return fact.start or fact.end


def _display_link(link: str) -> str:
    return link.removeprefix("https://").removeprefix("http://").removeprefix("www.").rstrip("/")


def _href(link: str) -> str:
    return link if link.startswith(("http://", "https://", "mailto:", "tel:")) else f"https://{link}"


def _split_label(text: str, fallback_label: str) -> tuple[str, str]:
    """ "Frontend: React, CSS" -> ("Frontend", "React, CSS"). No colon: use the fact's own label."""
    head, sep, rest = text.partition(":")
    if sep and 0 < len(head) <= 40:
        return head.strip(), rest.strip()
    return fallback_label, text


def _root(fact: Fact, facts: dict[str, Fact]) -> Fact:
    while fact.parent and fact.parent in facts:
        fact = facts[fact.parent]
    return fact


def _primary_bullet(line: CVLine, facts: dict[str, Fact]) -> Fact | None:
    """The deepest bullet a line cites: "job.x.b4.b2" over "job.x.b4" over "job.x"."""
    bullets = [facts[k] for k in line.fact_ids if k in facts and facts[k].kind == "bullet"]
    return max(bullets, key=lambda f: f.key.count("."), default=None)


def _owner(line: CVLine, facts: dict[str, Fact], kinds: tuple[str, ...]) -> Fact | None:
    """The job/project/education fact a line belongs to."""
    for key in line.fact_ids:
        fact = facts.get(key)
        if fact is None:
            continue
        root = _root(fact, facts)
        if root.kind in kinds:
            return root
    return None


def _job_entry(fact: Fact) -> Entry:
    heading = " · ".join(p for p in (fact.title, fact.employer) if p)
    return Entry(key=fact.key, heading=heading, right=_dates(fact))


def _project_entry(fact: Fact) -> Entry:
    entry = Entry(key=fact.key, heading=fact.name, stack=f"Stack: {', '.join(fact.stack)}" if fact.stack else "")
    if fact.link:
        entry.right, entry.right_link = _display_link(fact.link), _href(fact.link)
    else:
        entry.right = fact.note
    return entry


def _education_entry(fact: Fact) -> Entry:
    heading = " · ".join(p for p in (fact.title, fact.institution) if p)
    entry = Entry(key=fact.key, heading=heading, right=_dates(fact))
    if fact.text:
        entry.bullets.append(Bullet(text=fact.text, fact_key=fact.key))
    return entry


def _add_bullet(entry: Entry, text: str, bullet: Fact | None, owner: Fact, facts: dict[str, Fact]) -> None:
    """Add a line's text to its entry; a line citing a sub-point nests under its lead bullet.

    In the original CV, "Museum VR experience (...):" is a lead
    bullet with "◦" sub-points. If the line already repeats that lead's opening
    words, Claude merged the two, so it stays a normal bullet.
    """
    key = bullet.key if bullet else owner.key
    parent = facts.get(bullet.parent or "") if bullet else None
    if parent is not None and parent.kind == "bullet":
        lead_words = " ".join(parent.text.split()[:3]).lower()
        if not text.lower().startswith(lead_words):
            lead = next((b for b in entry.bullets if b.fact_key == parent.key), None)
            if lead is None:
                lead = Bullet(text=parent.text, fact_key=parent.key)
                entry.bullets.append(lead)
            lead.children.append(Bullet(text=text, fact_key=key))
            return
    entry.bullets.append(Bullet(text=text, fact_key=key))


def from_tailored(cv: TailoredCV, facts: FactSet, contact: Contact) -> CVDocument:
    """The tailored CV as it will be sent: reviewed wording, original wording for the rest."""
    by_key = facts.approved().by_key()
    doc = CVDocument(contact=contact)
    jobs: dict[str, Entry] = {}
    projects: dict[str, Entry] = {}
    education: dict[str, Entry] = {}
    profile_parts: list[str] = []

    for line in cv.lines:
        text = final_text(line)
        if not text:
            continue
        first = by_key.get(line.fact_ids[0]) if line.fact_ids else None
        if line.section == "profile":
            profile_parts.append(text)
        elif line.section == "skills":
            label, rest = _split_label(text, first.label if first else "")
            doc.skills.append(LabelLine(label=label, text=rest, fact_key=line.fact_ids[0] if line.fact_ids else ""))
        elif line.section == "additional":
            label, rest = _split_label(text, first.label if first else "")
            doc.additional.append(LabelLine(label=label, text=rest, fact_key=line.fact_ids[0] if line.fact_ids else ""))
        elif line.section == "experience":
            owner = _owner(line, by_key, ("job",))
            bullet = _primary_bullet(line, by_key)
            if owner is None or bullet is None:
                continue  # a header-only line: the header is printed from the facts
            entry = jobs.setdefault(owner.key, _job_entry(owner))
            _add_bullet(entry, strip_heading(text, owner), bullet, owner, by_key)   # the heading is printed above
        elif line.section == "projects":
            owner = _owner(line, by_key, ("project",))
            if owner is None:
                continue
            entry = projects.setdefault(owner.key, _project_entry(owner))
            bullet = _primary_bullet(line, by_key)
            if bullet is not None:
                _add_bullet(entry, strip_heading(text, owner), bullet, owner, by_key)
        elif line.section == "education":
            owner = _owner(line, by_key, ("education",))
            if owner is not None:
                education.setdefault(owner.key, _education_entry(owner))

    doc.profile = " ".join(profile_parts)
    # Jobs and qualifications keep the master CV's (date) order; projects keep Claude's relevance order.
    order = {f.key: i for i, f in enumerate(facts.facts)}
    doc.experience = sorted(jobs.values(), key=lambda e: order.get(e.key, 0))
    doc.projects = list(projects.values())
    doc.education = sorted(education.values(), key=lambda e: order.get(e.key, 0))
    return doc


def from_master(facts: FactSet, contact: Contact) -> CVDocument:
    """The master CV itself, every approved fact in its own words. Used to compare against the original PDF."""
    by_key = facts.approved().by_key()
    doc = CVDocument(contact=contact)
    for fact in facts.approved().facts:
        if fact.kind == "profile":
            doc.profile = fact.text
        elif fact.kind == "skill":
            doc.skills.append(LabelLine(label=fact.label, text=", ".join(fact.items), fact_key=fact.key))
        elif fact.kind == "extra":
            doc.additional.append(LabelLine(label=fact.label, text=fact.text, fact_key=fact.key))
        elif fact.kind == "job":
            doc.experience.append(_job_entry(fact))
        elif fact.kind == "project":
            doc.projects.append(_project_entry(fact))
        elif fact.kind == "education":
            doc.education.append(_education_entry(fact))
    entries = {e.key: e for e in doc.experience + doc.projects}
    for fact in facts.approved().facts:
        if fact.kind == "bullet":
            owner = _root(fact, by_key)
            if owner.key in entries:
                _add_bullet(entries[owner.key], fact.text, fact, owner, by_key)
    return doc
