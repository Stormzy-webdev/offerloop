"""How long an agency's silence means no, read from the advert text (code, not Claude).

Agency adverts often end with a line like "If you have not had a response within two weeks, please consider
your application unsuccessful". That line gives a date after which waiting is pointless and a follow-up
message is noise. Only a sentence that says BOTH "no reply" and "unsuccessful" counts, so "we will reply
within 5 days" is not mistaken for it.
"""

from __future__ import annotations

import math
import re

_NUMBERS = {"a": 1, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7,
            "eight": 8, "nine": 9, "ten": 10, "twelve": 12}
_NUMBER = r"(\d{1,2}|" + "|".join(_NUMBERS) + r")"
_DURATION = re.compile(_NUMBER + r"(?:\s*-\s*\d{1,2})?\s+(working\s+|business\s+)?(day|week)s?\b", re.IGNORECASE)
# "not heard", "no response", "have not been contacted", "no feedback"...
_NO_REPLY = re.compile(
    r"(?:\bnot|n't|\bnever)\s+(?:\w+\s+){0,2}?(?:hear|heard|had|received|been\s+contacted|get|got)\b"
    r"|\bno\s+(?:response|reply|feedback|contact|word)\b"
    r"|\bunless\s+you\s+hear\b|\bonly\s+(?:shortlisted|successful)\s+candidates\b",
    re.IGNORECASE)
_UNSUCCESSFUL = re.compile(r"\bunsuccessful\b|\bnot\s+(?:been\s+)?successful\b|\bhas\s+not\s+progressed\b|\bnot\s+progress", re.IGNORECASE)
_MAX_DAYS = 60


def silence_days(text: str) -> int | None:
    """Calendar days of silence after which the agency says it's a no, or None if the advert doesn't say."""
    for sentence in re.split(r"(?<=[.!?])\s+|\n+", text):
        if not (_NO_REPLY.search(sentence) and _UNSUCCESSFUL.search(sentence)):
            continue
        match = _DURATION.search(sentence)
        if match is None:
            continue
        raw = match.group(1).lower()
        count = int(raw) if raw.isdigit() else _NUMBERS[raw]
        if match.group(3).lower() == "week":
            days = count * 7
        else:
            days = math.ceil(count * 7 / 5) if match.group(2) else count   # working days -> calendar days
        if 1 <= days <= _MAX_DAYS:
            return days
    return None
