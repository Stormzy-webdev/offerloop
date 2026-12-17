"""Remove a repeated heading from the start of a CV bullet.

The PDF prints each job's heading (title, employer, dates) and each project's
heading (name, stack) above its bullets. Claude sometimes starts the first bullet
with that heading as well: "Junior Developer, Lantern Logistics (Mar 2024 - Present):
Promoted from intern...". This drops such a prefix, so the heading appears once.

A prefix is only dropped when it names the owner (its title, employer or project
name), so a real lead-in like "Museum VR experience: ..." is kept.
"""

from __future__ import annotations

import re

from ..cv.facts import Fact

MAX_PREFIX = 160   # a heading is short; a colon later in a long sentence isn't one


def owner_of(fact_ids: list[str], facts: dict[str, Fact], kinds: tuple[str, ...] = ("job", "project")) -> Fact | None:
    """The job or project a line belongs to: walk each cited fact up to its root."""
    for key in fact_ids:
        fact = facts.get(key)
        while fact is not None and fact.parent and fact.parent in facts:
            fact = facts[fact.parent]
        if fact is not None and fact.kind in kinds:
            return fact
    return None


def _names(owner: Fact) -> list[str]:
    return [n.lower() for n in (owner.title, owner.employer, owner.name) if n and len(n) >= 3]


def strip_heading(text: str, owner: Fact | None) -> str:
    """The bullet without a leading "<heading>: " that repeats its job or project heading."""
    if owner is None:
        return text
    match = re.match(r"\s*(.{3,%d}?):\s+(\S.*)" % MAX_PREFIX, text, re.DOTALL)
    if not match:
        return text
    prefix, rest = match.group(1).lower(), match.group(2)
    if any(name in prefix for name in _names(owner)):
        return rest[0].upper() + rest[1:]
    return text
