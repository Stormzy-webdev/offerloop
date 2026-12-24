"""Tidy an advert's job title for the headline and the PDF file name.

Adverts add clutter to the title: "Jnr C# Developer (AI Experience) - Hybrid", "Data Analyst (Contract)",
"Developer - Ref ITE0083". The headline should read like a role, and the file name shouldn't carry
"Hybrid". The patterns live in config/title_suffixes.txt. The job itself keeps its full title.
"""

from __future__ import annotations


from ..config import title_suffixes


def clean_title(title: str) -> str:
    """The title without trailing work-type, contract and reference clutter. Never returns an empty string."""
    cleaned = title.strip()
    changed = True
    while changed:
        changed = False
        for pattern in title_suffixes():
            shorter = pattern.sub("", cleaned).strip()
            if shorter and shorter != cleaned:
                cleaned, changed = shorter, True
    return cleaned
