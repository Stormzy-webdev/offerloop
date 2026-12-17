"""A provisional job title from the pasted text, for jobs that haven't been analysed yet.

Pasted adverts start with website clutter (menus, buttons). The first line that looks
like a title is almost always the job title. This is only a guess shown in the job list;
it is never saved as the job's title (Claude reads the real one when you analyse).
"""

from __future__ import annotations

import re

from ..config import title_clutter

MIN_LENGTH = 3
MAX_LENGTH = 80


def guess_title(raw_text: str) -> str | None:
    clutter = title_clutter()
    for line in raw_text.splitlines():
        line = line.strip()
        if not MIN_LENGTH <= len(line) <= MAX_LENGTH:
            continue
        if line.lower().rstrip(".!") in clutter:
            continue
        if not re.search(r"[A-Za-z]{3}", line):       # only digits and punctuation ("1,204 applicants", "· · ·")
            continue
        if re.search(r"\b\d+\s+(applicants?|connections?|followers?|notifications?)\b", line, re.IGNORECASE):
            continue
        return line
    return None
