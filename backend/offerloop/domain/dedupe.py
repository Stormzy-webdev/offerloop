"""Has this advert been saved before? Warn, never block.

Two checks, in this order:
1. Same normalised text (exact, via the stored hash).
2. Very similar text. The same advert copied from LinkedIn and from PNet
   comes with different menus and "similar jobs" around it, so the texts
   never match exactly. We split each text into overlapping 5-word chunks
   ("shingles") and ask: what share of the SHORTER text's chunks also
   appear in the other? Using the shorter text means extra clutter on one
   side doesn't hide the match.
A third check, same company and title, needs the analysis and is
same_role().
"""

from __future__ import annotations

from .normalise import normalise_text

SHINGLE_WORDS = 5
# 0.7, not higher: short adverts with clutter on both sides score around 0.8,
# and this only warns, so a rare false alarm (two adverts sharing a long
# "About us" block) costs little.
SIMILAR_AT = 0.7  # share of shared chunks that counts as "the same advert"


def shingles(text: str, size: int = SHINGLE_WORDS) -> set[str]:
    words = normalise_text(text).split()
    if len(words) < size:
        return {" ".join(words)} if words else set()
    return {" ".join(words[i : i + size]) for i in range(len(words) - size + 1)}


def overlap(a: set[str], b: set[str]) -> float:
    """Share of the smaller set that is also in the larger one (0 to 1)."""
    if not a or not b:
        return 0.0
    return len(a & b) / min(len(a), len(b))


def same_role(company_a: str | None, title_a: str | None, company_b: str | None, title_b: str | None) -> bool:
    """Same company and same title, ignoring case and punctuation. Both must be known."""
    if not (company_a and title_a and company_b and title_b):
        return False
    return normalise_text(company_a) == normalise_text(company_b) and normalise_text(title_a) == normalise_text(title_b)
