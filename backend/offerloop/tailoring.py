"""The tailored CV: Claude's proposed lines, their fact checks, and the user's decisions.

Each line starts as:
- "accepted" if Claude left it unchanged (nothing to decide), or
- "proposed" if it was reworded, shortened or reordered.

The user can then, per line:
- accept  - use the proposed text (only if it passed the fact check, or was overridden)
- reject  - keep the original wording from the facts instead
- edit    - write their own text; it is fact-checked the same way
- override - unblock a blocked line with one click; recorded as an event
- add_source - cite another fact that holds the missing claim (the line said something
               true, but pointed at the wrong fact); the line is checked again

Whatever is still "proposed" when the PDF is made uses the original
wording, so nothing unreviewed or unchecked ever reaches a sent CV.
"""

from __future__ import annotations

import json
import re
import sqlite3
from datetime import datetime, timezone
from typing import Literal

from pydantic import BaseModel

from .ai.schema import AnalysisReply
from .cv.facts import Fact, FactSet, get_version
from .domain.factcheck import FactChecker, LineCheck
from .domain.heading import owner_of, strip_heading
from .events import record_event

LineState = Literal["proposed", "accepted", "rejected", "edited"]
Action = Literal["accept", "reject", "edit", "override", "add_source", "pin", "unpin"]


class CVLine(BaseModel):
    id: str
    section: str
    text: str                 # what the CV shows if this line is used as it stands
    proposed_text: str        # Claude's version, kept so a reject or edit can be undone
    original_text: str        # the facts' own wording
    fact_ids: list[str]
    change_type: str
    reason: str
    state: LineState
    check: LineCheck
    override_at: str | None = None
    # "Keep this": the bullet is never cut to fit two pages (see pdf/render.py). Stored in lines_json, so no migration.
    pinned: bool = False

    @property
    def blocked(self) -> bool:
        return not self.check.ok and self.override_at is None


class TailoredCV(BaseModel):
    id: int
    job_id: int
    analysis_id: int
    fact_version_id: int
    headline: str
    headline_check: LineCheck
    # The headline under your name. Proposed until you accept it; until then (or if
    # it fails the check) the PDF uses the headline from your contact details.
    headline_state: Literal["proposed", "accepted", "rejected"] = "proposed"
    lines: list[CVLine]
    updated_at: str


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def original_wording(fact_ids: list[str], facts: dict[str, Fact], keep_skills: bool = True) -> str:
    """The facts' own words for a line, used when a change is rejected.

    keep_skills=False leaves out skill groups. A bullet often cites one only to back a word
    ("REST API"), and "Built X. Backend: Python, FastAPI" is not a bullet anyone would write.
    """
    texts = []
    for key in fact_ids:
        fact = facts.get(key)
        if fact is None:
            continue
        if fact.kind == "skill":
            if keep_skills:
                texts.append(f"{fact.label}: {', '.join(fact.items)}")
        elif fact.text:
            texts.append(fact.text)
    return " ".join(texts)


def original_profile(fact_ids: list[str], facts: dict[str, Fact]) -> str:
    """The fallback for the profile: your own profile fact, if the line cites it.

    A profile often cites many facts (jobs, skills, education). Joining all their texts, as
    original_wording does for a bullet, gives a wall of text that no CV should print. So a
    rejected or blocked profile falls back to the profile you wrote in the Master CV.
    """
    # Cited or not: a profile that forgot to cite it still falls back to your own profile.
    for fact in sorted(facts.values(), key=lambda f: f.key not in fact_ids):
        if fact.kind == "profile" and fact.text:
            return fact.text
    return original_wording(fact_ids, facts)


def build_lines(reply: AnalysisReply, facts: FactSet) -> tuple[list[CVLine], LineCheck]:
    checker = FactChecker(facts)
    by_key = facts.approved().by_key()
    lines: list[CVLine] = []
    for section in reply.tailored_cv.sections:
        for item in section.items:
            if section.name in ("experience", "projects"):
                # The CV prints the job or project heading above its bullets; drop it if Claude repeated it.
                item = item.model_copy(update={"text": strip_heading(item.text, owner_of(item.fact_ids, by_key))})
            if section.name == "profile":
                original = original_profile(item.fact_ids, by_key)
            elif section.name == "skills":
                original = original_wording(item.fact_ids, by_key)
            else:
                # A bullet's own facts, without the skill groups it cites (unless that's all it cites).
                original = (original_wording(item.fact_ids, by_key, keep_skills=False)
                            or original_wording(item.fact_ids, by_key))
            unchanged = item.change_type == "unchanged" or item.text.strip() == original.strip()
            lines.append(
                CVLine(
                    id=f"l{len(lines) + 1}",
                    section=section.name,
                    text=item.text,
                    proposed_text=item.text,
                    original_text=original or item.text,
                    fact_ids=item.fact_ids,
                    change_type="unchanged" if unchanged else item.change_type,
                    reason=item.reason,
                    state="accepted" if unchanged else "proposed",
                    check=checker.check(item.text, item.fact_ids, free_label=section.name == "skills"),
                )
            )
    # The headline names the role you're applying for ("Junior Full Stack Developer, React, Python"),
    # not a job you've held, so the advert's job title is allowed in it. Only its names, though:
    # a technology in the title (".NET Developer") must still be in your facts.
    headline_check = checker.check(reply.tailored_cv.headline, reply.tailored_cv.headline_fact_ids,
                                   names_from=reply.job.title)
    return lines, headline_check


def _carry_over_decisions(old: TailoredCV, lines: list[CVLine], checker: FactChecker) -> int:
    """Copy your Accept / Keep original / Edit decisions from the previous tailored CV.

    A new line matches an old one when it has the same section, the same proposed wording
    and the same facts, so only lines Claude produced again unchanged keep their state.
    An edit is only kept if it still passes the fact check against the current facts.
    Returns how many lines took over a decision.
    """
    def key(line: CVLine) -> tuple:
        return (line.section, line.proposed_text.strip(), tuple(sorted(line.fact_ids)))

    earlier = {key(line): line for line in old.lines if line.state != "proposed"}
    carried = 0
    for line in lines:
        before = earlier.get(key(line))
        if before is None or line.state != "proposed":
            continue
        if before.state == "rejected":
            line.text, line.state = line.original_text, "rejected"
        elif before.state in ("accepted", "edited"):
            if before.state == "edited":
                check = checker.check(before.text, line.fact_ids, free_label=line.section == "skills")
                if not check.ok:
                    continue   # the facts changed under your edit: ask again
                line.text, line.check = before.text, check
            line.state = before.state
            if not line.check.ok and before.override_at:
                line.override_at = before.override_at   # you had overridden this same block
        carried += 1
    return carried


def create_tailored_cv(conn: sqlite3.Connection, job_id: int, analysis_id: int, fact_version_id: int,
                       reply: AnalysisReply, facts: FactSet) -> int:
    lines, headline_check = build_lines(reply, facts)
    headline_state = "proposed"
    previous = conn.execute("SELECT id FROM tailored_cvs WHERE job_id = ? ORDER BY id DESC LIMIT 1", (job_id,)).fetchone()
    if previous is not None:
        old = get_tailored_cv(conn, previous["id"])
        if old is not None:
            _carry_over_decisions(old, lines, FactChecker(facts))
            if old.headline.strip() == reply.tailored_cv.headline.strip():
                headline_state = old.headline_state
    payload = {"headline": reply.tailored_cv.headline, "headline_check": headline_check.model_dump(),
               "headline_state": headline_state, "lines": [line.model_dump() for line in lines]}
    cursor = conn.execute(
        "INSERT INTO tailored_cvs (job_id, analysis_id, fact_version_id, lines_json, updated_at) VALUES (?, ?, ?, ?, ?)",
        (job_id, analysis_id, fact_version_id, json.dumps(payload), _now()),
    )
    conn.commit()
    return int(cursor.lastrowid or 0)


def get_tailored_cv(conn: sqlite3.Connection, tailored_id: int) -> TailoredCV | None:
    row = conn.execute("SELECT * FROM tailored_cvs WHERE id = ?", (tailored_id,)).fetchone()
    return _row_to_cv(row) if row else None


def latest_tailored_cv(conn: sqlite3.Connection, analysis_id: int) -> TailoredCV | None:
    row = conn.execute(
        "SELECT * FROM tailored_cvs WHERE analysis_id = ? ORDER BY id DESC LIMIT 1", (analysis_id,)
    ).fetchone()
    return _row_to_cv(row) if row else None


def _row_to_cv(row: sqlite3.Row) -> TailoredCV:
    payload = json.loads(row["lines_json"])
    return TailoredCV(
        id=row["id"], job_id=row["job_id"], analysis_id=row["analysis_id"], fact_version_id=row["fact_version_id"],
        headline=payload["headline"], headline_check=LineCheck(**payload["headline_check"]),
        headline_state=payload.get("headline_state", "proposed"),  # older rows have none
        lines=[CVLine(**line) for line in payload["lines"]], updated_at=row["updated_at"],
    )


def _save(conn: sqlite3.Connection, cv: TailoredCV) -> None:
    payload = {"headline": cv.headline, "headline_check": cv.headline_check.model_dump(),
               "headline_state": cv.headline_state, "lines": [line.model_dump() for line in cv.lines]}
    conn.execute("UPDATE tailored_cvs SET lines_json = ?, updated_at = ? WHERE id = ?",
                 (json.dumps(payload), _now(), cv.id))
    conn.commit()


class LineError(Exception):
    pass


def apply_action(conn: sqlite3.Connection, cv: TailoredCV, line_id: str, action: Action,
                 text: str | None, facts: FactSet) -> TailoredCV:
    line = next((ln for ln in cv.lines if ln.id == line_id), None)
    if line is None:
        raise LineError("Line not found.")
    checker = FactChecker(facts)

    if action in ("pin", "unpin"):
        line.pinned = action == "pin"
        _save(conn, cv)
        return cv

    if action == "accept":
        if line.state == "rejected":  # accepting again after a reject brings Claude's text back
            line.text = line.proposed_text
            line.check = checker.check(line.text, line.fact_ids, free_label=line.section == "skills")
        if line.blocked:
            raise LineError("This line is blocked by the fact check. Edit it, keep the original, or override.")
        line.state = "accepted"
    elif action == "reject":
        line.text = line.original_text
        line.state = "rejected"
        line.check = checker.check(line.text, line.fact_ids, free_label=line.section == "skills")
        line.override_at = None
    elif action == "edit":
        if not text or not text.strip():
            raise LineError("The edited line is empty.")
        line.text = text.strip()
        line.state = "edited"
        line.check = checker.check(line.text, line.fact_ids, free_label=line.section == "skills")
        line.override_at = None  # a new text needs a new decision
    elif action == "add_source":
        # The claim is true in another fact; cite it too. `text` carries that fact's key.
        if not text or text not in checker.facts:
            raise LineError("That fact doesn't exist in this CV version.")
        if text not in line.fact_ids:
            line.fact_ids.append(text)
        line.check = checker.check(line.text, line.fact_ids, free_label=line.section == "skills")
        record_event(conn, cv.job_id, "source_added", {"tailored_cv_id": cv.id, "line_id": line.id, "fact": text})
    elif action == "override":
        if line.check.ok:
            raise LineError("This line isn't blocked.")
        line.override_at = _now()
        if line.state == "proposed":
            line.state = "accepted"
        record_event(conn, cv.job_id, "factcheck_override",
                     {"tailored_cv_id": cv.id, "line_id": line.id, "text": line.text, "problems": line.check.problems})
    _save(conn, cv)
    return cv


def refresh_checks(conn: sqlite3.Connection, cv: TailoredCV, facts: FactSet) -> TailoredCV:
    """Re-run the fact check on lines that failed it, with the current checker.

    When the checker improves (a bug fix, a new alias), old CVs pick that up
    on their next view instead of keeping a stale block. Only failed checks
    are redone, so this is cheap, and it never changes any decision you made.
    """
    checker = FactChecker(facts)
    changed = False
    for line in cv.lines:
        if not line.check.ok:
            fresh = checker.check(line.text, line.fact_ids, free_label=line.section == "skills")
            if fresh != line.check:
                line.check, changed = fresh, True
    if changed:
        _save(conn, cv)
    return cv


def _new_original(line: CVLine, by_key: dict[str, Fact]) -> str:
    """What this line's original wording is under the current rules (see build_lines)."""
    if line.section == "profile":
        return original_profile(line.fact_ids, by_key)
    if line.section == "skills":
        return original_wording(line.fact_ids, by_key)
    return original_wording(line.fact_ids, by_key, keep_skills=False) or original_wording(line.fact_ids, by_key)


def refresh_originals(conn: sqlite3.Connection, cv: TailoredCV) -> TailoredCV:
    """Repair CVs made before the fallback wording was fixed (24 Dec).

    Back then a line's "original" was every cited fact joined together: a profile became a wall of
    text and a bullet got a skill list glued on. A stored original is replaced only when it equals
    exactly what the old rule produced, so nothing you wrote is touched. A rejected line shows its
    original, so it moves with it. Accepted and edited text is never changed.
    """
    version = get_version(conn, cv.fact_version_id)
    if version is None:
        return cv
    checker = FactChecker(FactSet(facts=version.facts))
    by_key = checker.facts
    changed = False
    for line in cv.lines:
        if line.section == "skills":
            continue
        old = original_wording(line.fact_ids, by_key)
        new = _new_original(line, by_key)
        if not new or new == old or line.original_text != old:
            continue
        was_showing_original = line.state == "rejected" and line.text == line.original_text
        line.original_text = new
        if was_showing_original:
            line.text = new
            line.check = checker.check(new, line.fact_ids)
        changed = True
    if changed:
        _save(conn, cv)
    return cv


def accept_all(conn: sqlite3.Connection, cv: TailoredCV) -> tuple[TailoredCV, int]:
    """Accept every proposed line that passed the check. Returns how many were left (blocked)."""
    left = 0
    for line in cv.lines:
        if line.state == "proposed":
            if line.blocked:
                left += 1
            else:
                line.state = "accepted"
    if cv.headline_state == "proposed" and cv.headline_check.ok:
        cv.headline_state = "accepted"
    _save(conn, cv)
    return cv, left


def edit_headline(conn: sqlite3.Connection, cv: TailoredCV, text: str, facts: FactSet, job_title: str) -> TailoredCV:
    """Write the headline yourself. It's checked like Claude's (the advert's job title is allowed)
    and used in the PDF once it passes."""
    text = text.strip()
    if not text:
        raise LineError("The headline is empty.")
    # Your own headline may draw on any of your facts, so it's checked against all of them.
    every_fact = [f.key for f in facts.approved().facts]
    cv.headline = text
    cv.headline_check = FactChecker(facts).check(text, every_fact, names_from=job_title)
    cv.headline_state = "accepted"
    _save(conn, cv)
    record_event(conn, cv.job_id, "headline_edited", {"tailored_cv_id": cv.id})
    return cv


def headline_action(conn: sqlite3.Connection, cv: TailoredCV, action: Literal["accept", "reject"]) -> TailoredCV:
    """Use the suggested headline, or keep the one from your contact details."""
    if action == "accept" and not cv.headline_check.ok:
        raise LineError("This headline names something your facts don't show. Keep your own headline instead.")
    cv.headline_state = "accepted" if action == "accept" else "rejected"
    _save(conn, cv)
    return cv


def final_headline(cv: TailoredCV, own_headline: str) -> str:
    """The headline a sent CV uses: the suggestion only if accepted and checked."""
    if cv.headline_state == "accepted" and cv.headline_check.ok and cv.headline.strip():
        return cv.headline.strip()
    return own_headline


def final_text(line: CVLine) -> str | None:
    """The text a sent CV uses for this line (None = leave the line out).

    Unreviewed or still-blocked changes fall back to the facts' own words.
    """
    if line.state == "proposed" or line.blocked:
        return line.original_text or None
    return line.text


# ---- Bullets Claude left out ----------------------------------------------------------------

class LeftOut(BaseModel):
    """A bullet in your facts that this tailored CV doesn't use: you can add it back as written."""
    key: str
    owner: str        # "Junior Developer · Lantern Logistics" or the project name
    text: str
    shows_build: bool  # it says you built or coded something (worth keeping, by your rules)
    owner_in_cv: bool = True   # False: the whole project is missing from this CV


def left_out(cv: TailoredCV, facts: FactSet, build_starts: list[str]) -> list[LeftOut]:
    """Bullets of your jobs and projects that no line cites, including projects missing from this CV."""
    by_key = facts.approved().by_key()
    cited = {key for line in cv.lines for key in line.fact_ids}
    projects_in_cv = {o.key for line in cv.lines if (o := owner_of(line.fact_ids, by_key, ("project",)))}
    found = []
    for fact in by_key.values():
        if fact.kind != "bullet" or fact.key in cited or not fact.text.strip():
            continue
        owner = owner_of([fact.key], by_key)
        if owner is None:
            continue
        if fact.parent in cited and by_key[fact.parent].kind == "bullet":
            continue   # a sub-point of a lead bullet that is already in: it reads as part of that
        label = owner.name or " · ".join(p for p in (owner.title, owner.employer) if p)
        lowered = " " + fact.text.lower()
        shows = any(re.search(rf"(?<![a-z]){re.escape(start)}", lowered) for start in build_starts)
        in_cv = owner.kind == "job" or owner.key in projects_in_cv
        found.append(LeftOut(key=fact.key, owner=label, text=fact.text.strip(), shows_build=shows, owner_in_cv=in_cv))
    return found


def add_fact_line(conn: sqlite3.Connection, cv: TailoredCV, fact_key: str, facts: FactSet) -> TailoredCV:
    """Put a left-out bullet back, in your facts' own words, after the other lines of its job or project."""
    by_key = facts.approved().by_key()
    fact = by_key.get(fact_key)
    if fact is None or fact.kind != "bullet":
        raise LineError("That bullet isn't in this CV's facts.")
    if any(fact_key in line.fact_ids for line in cv.lines):
        raise LineError("That bullet is already in the CV.")
    owner = owner_of([fact_key], by_key)
    if owner is None:
        raise LineError("That bullet doesn't belong to a job or project.")
    section = "experience" if owner.kind == "job" else "projects"
    number = max((int(line.id[1:]) for line in cv.lines if line.id[1:].isdigit()), default=0) + 1
    checker = FactChecker(facts)
    line = CVLine(
        id=f"l{number}", section=section, text=fact.text.strip(), proposed_text=fact.text.strip(),
        original_text=fact.text.strip(), fact_ids=[fact_key], change_type="added", reason="Added back by you.",
        state="accepted", check=checker.check(fact.text, [fact_key]),
    )
    # After the last line of the same job or project; failing that, at the end of its section.
    same_owner = [i for i, ln in enumerate(cv.lines) if owner_of(ln.fact_ids, by_key) == owner]
    same_section = [i for i, ln in enumerate(cv.lines) if ln.section == section]
    at = (same_owner or same_section or [len(cv.lines) - 1])[-1] + 1
    cv.lines.insert(at, line)
    _save(conn, cv)
    record_event(conn, cv.job_id, "line_added", {"tailored_cv_id": cv.id, "fact": fact_key})
    return cv


def remove_added_line(conn: sqlite3.Connection, cv: TailoredCV, line_id: str) -> TailoredCV:
    """Take out a bullet you added back. Only those: Claude's lines are kept or reworded, never deleted."""
    line = next((ln for ln in cv.lines if ln.id == line_id), None)
    if line is None or line.change_type != "added":
        raise LineError("Only a bullet you added back can be removed.")
    cv.lines.remove(line)
    _save(conn, cv)
    return cv

def move_project(conn: sqlite3.Connection, cv: TailoredCV, project_key: str, direction: Literal["up", "down"],
                 facts: FactSet) -> TailoredCV:
    """Move a project one place up or down. The PDF lists projects in the order their lines come."""
    by_key = facts.approved().by_key()
    slots = [i for i, line in enumerate(cv.lines) if line.section == "projects"]
    # Group the project lines by project, in the order the projects first appear.
    groups: list[tuple[str, list[CVLine]]] = []
    for i in slots:
        line = cv.lines[i]
        owner = owner_of(line.fact_ids, by_key, ("project",))
        key = owner.key if owner else line.id
        for name, members in groups:
            if name == key:
                members.append(line)
                break
        else:
            groups.append((key, [line]))
    at = next((n for n, (name, _) in enumerate(groups) if name == project_key), None)
    if at is None:
        raise LineError("That project isn't in this CV.")
    other = at - 1 if direction == "up" else at + 1
    if not 0 <= other < len(groups):
        return cv   # already first or last
    groups[at], groups[other] = groups[other], groups[at]
    # Put the lines back into the same positions, in the new order.
    for i, line in zip(slots, [line for _, members in groups for line in members]):
        cv.lines[i] = line
    _save(conn, cv)
    return cv