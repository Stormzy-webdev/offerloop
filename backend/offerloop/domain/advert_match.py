"""Which bullets share something with what the advert asks for? Used to decide what to cut LAST.

When the CV is over two pages, bullets are cut one at a time. Claude's relevance order doesn't look at the
advert's own words, so a bullet like "covered it with 101 unit tests" could go first even when the advert
says "develop and execute unit tests". This module finds the overlap, in code, with no Claude call:
- the skills and tools the advert names (the same known terms the fact check uses), and
- the topics in config/tailoring.toml [trim.topics] (testing, documentation, agile...).
"""

from __future__ import annotations

from collections.abc import Callable

from ..config import tailoring_rules
from .factcheck import _Vocabulary, find_terms


def _topics(text: str) -> set[str]:
    lowered = text.lower()
    topics = tailoring_rules().trim.get("topics", {})
    return {name for name, phrases in topics.items() if any(phrase in lowered for phrase in phrases)}


def advert_matcher(asks: list[str], vocab: _Vocabulary) -> Callable[[str], bool]:
    """A function that says whether a bullet's text shares a skill or topic with the advert's requirements and duties."""
    wanted_terms: set[str] = set()
    wanted_topics: set[str] = set()
    for ask in asks:
        wanted_terms |= find_terms(ask, vocab, in_line=False)[0]
        wanted_topics |= _topics(ask)

    def matches(text: str) -> bool:
        return bool(find_terms(text, vocab, in_line=True)[0] & wanted_terms or _topics(text) & wanted_topics)

    return matches
