"""When was a job posted, and when does it close? Worked out in code, not by Claude.

Job sites show the posting date as a phrase ("3 days ago", "Reposted 2 weeks
ago") or a date ("Published: 12 December 2026"). Relative phrases are turned
into a real date using the moment the advert was pasted, not today, so the
answer doesn't drift as time passes.

Only the FIRST relative phrase counts. Pasted pages often end with a
"similar jobs" list that has its own "1 week ago" labels; the posting's own
date comes before those.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date, timedelta
from typing import Literal

Freshness = Literal["New", "Recent", "Old", "Unknown"]

_UNIT_DAYS = {"minute": 0, "hour": 0, "day": 1, "week": 7, "month": 30, "year": 365}
_NUMBER_WORDS = {"a": 1, "an": 1, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6}

# "3 days ago", "30+ days ago", "a month ago", "2 weeks ago"
_RELATIVE = re.compile(
    r"\b(\d+|a|an|one|two|three|four|five|six)\+?\s*(minute|hour|day|week|month|year)s?\s+ago\b",
    re.IGNORECASE,
)
_TODAY = re.compile(r"\b(posted|published|listed)\s+(today|just now)\b|\bjust posted\b", re.IGNORECASE)
_YESTERDAY = re.compile(r"\b(posted|published|listed)\s+yesterday\b", re.IGNORECASE)

_MONTHS = {
    m: i + 1
    for i, names in enumerate(
        [("jan", "january"), ("feb", "february"), ("mar", "march"), ("apr", "april"), ("may",),
         ("jun", "june"), ("jul", "july"), ("aug", "august"), ("sep", "sept", "september"),
         ("oct", "october"), ("nov", "november"), ("dec", "december")]
    )
    for m in names
}
_MONTH_NAMES = "|".join(sorted(_MONTHS, key=len, reverse=True))
# 12 December 2026 | 12 Dec 2026 | December 12, 2026 | 2026-12-12 | 12/12/2026 (day first, as in South Africa)
_DATE = (
    rf"(?P<d1>\d{{1,2}})(?:st|nd|rd|th)?\s+(?P<m1>{_MONTH_NAMES})\.?,?\s+(?P<y1>\d{{4}})"
    rf"|(?P<m2>{_MONTH_NAMES})\.?\s+(?P<d2>\d{{1,2}})(?:st|nd|rd|th)?,?\s+(?P<y2>\d{{4}})"
    r"|(?P<y3>\d{4})-(?P<m3>\d{1,2})-(?P<d3>\d{1,2})"
    r"|(?P<d4>\d{1,2})[/.](?P<m4>\d{1,2})[/.](?P<y4>\d{4})"
)
# A date only counts as the posting date when a posting word is just before it.
_POSTED_DATE = re.compile(rf"\b(?:date\s+)?(?:posted|published|listed|advertised)(?:\s+on)?\s*:?\s*(?:{_DATE})", re.IGNORECASE)
_CLOSING_DATE = re.compile(
    rf"\b(?:closing\s+date|closes(?:\s+on)?|apply\s+(?:by|before)|deadline|applications\s+close(?:\s+on)?)\s*:?\s*(?:{_DATE})",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class FoundDate:
    value: date
    basis: str  # the text it came from, shown on screen so the user can check it


def _date_from_match(match: re.Match) -> date | None:
    g = match.groupdict()
    try:
        if g["y1"]:
            return date(int(g["y1"]), _MONTHS[g["m1"].lower()], int(g["d1"]))
        if g["y2"]:
            return date(int(g["y2"]), _MONTHS[g["m2"].lower()], int(g["d2"]))
        if g["y3"]:
            return date(int(g["y3"]), int(g["m3"]), int(g["d3"]))
        if g["y4"]:
            return date(int(g["y4"]), int(g["m4"]), int(g["d4"]))
    except ValueError:  # e.g. 31 February
        return None
    return None


def posted_date(text: str, pasted_on: date) -> FoundDate | None:
    """The posting date, or None when the text doesn't say."""
    candidates: list[tuple[int, FoundDate]] = []  # (position in text, result)

    relative = _RELATIVE.search(text)
    if relative:
        amount_text, unit = relative.group(1).lower(), relative.group(2).lower()
        amount = int(amount_text) if amount_text.isdigit() else _NUMBER_WORDS[amount_text]
        days = amount * _UNIT_DAYS[unit]
        candidates.append((relative.start(), FoundDate(pasted_on - timedelta(days=days), relative.group(0))))
    for pattern, days in ((_TODAY, 0), (_YESTERDAY, 1)):
        found = pattern.search(text)
        if found:
            candidates.append((found.start(), FoundDate(pasted_on - timedelta(days=days), found.group(0))))
    absolute = _POSTED_DATE.search(text)
    if absolute:
        value = _date_from_match(absolute)
        if value and value <= pasted_on:
            candidates.append((absolute.start(), FoundDate(value, absolute.group(0))))

    if not candidates:
        return None
    return min(candidates, key=lambda c: c[0])[1]  # the earliest mention wins


def closing_date(text: str) -> FoundDate | None:
    found = _CLOSING_DATE.search(text)
    if not found:
        return None
    value = _date_from_match(found)
    return FoundDate(value, found.group(0)) if value else None


def parse_date_text(text: str, pasted_on: date) -> date | None:
    """A date phrase on its own (e.g. Claude's extracted closing date)."""
    if not text.strip():
        return None
    relative = posted_date(text, pasted_on)
    if relative:
        return relative.value
    any_date = re.search(_DATE, text, re.IGNORECASE)
    return _date_from_match(any_date) if any_date else None


def freshness(posted: date | None, today: date) -> Freshness:
    if posted is None:
        return "Unknown"
    days = (today - posted).days
    if days <= 3:
        return "New"
    if days <= 14:
        return "Recent"
    return "Old"
