"""Text normalisation shared by the cache and the duplicate check.

Two pastes of the same advert rarely match character for character:
spacing, line breaks, curly quotes and case differ. Normalising first
makes "the same text" mean what a person would mean by it.
"""

from __future__ import annotations

import hashlib
import re
import unicodedata

_NON_WORD = re.compile(r"[^\w]+", re.UNICODE)


def normalise_text(text: str) -> str:
    """Lowercase words separated by single spaces; punctuation and layout removed."""
    # NFKC turns look-alike characters (non-breaking spaces, ligatures,
    # full-width letters) into their plain forms.
    text = unicodedata.normalize("NFKC", text).lower()
    return _NON_WORD.sub(" ", text).strip()


def text_hash(text: str) -> str:
    return hashlib.sha256(normalise_text(text).encode("utf-8")).hexdigest()
