"""Reads the tunable files in config/.

Each loader is cached: the files are read once per process. Restart the app
after editing them.
"""

from __future__ import annotations

import re
import tomllib
from functools import cache
from pathlib import Path

from pydantic import BaseModel

from .paths import CONFIG_DIR


def _lines(name: str) -> list[str]:
    """Non-empty, non-comment lines of a text config file."""
    text = (CONFIG_DIR / name).read_text(encoding="utf-8")
    return [line.strip() for line in text.splitlines() if line.strip() and not line.strip().startswith("#")]


@cache
def banned_words() -> tuple[str, ...]:
    return tuple(word.lower() for word in _lines("banned_words.txt"))


@cache
def tech_terms() -> tuple[str, ...]:
    return tuple(_lines("tech_terms.txt"))


@cache
def common_capitals() -> frozenset[str]:
    """Capitalised words that are ordinary words, not names (CV, PDF, AI...): never fact-checked as names."""
    return frozenset(line.lower() for line in _lines("common_capitals.txt"))


@cache
def title_clutter() -> frozenset[str]:
    return frozenset(line.lower() for line in _lines("title_clutter.txt"))


@cache
def term_aliases() -> dict[str, list[str]]:
    """Canonical name -> other spellings."""
    with open(CONFIG_DIR / "term_aliases.toml", "rb") as f:
        return tomllib.load(f)


class VerdictRules(BaseModel):
    apply_at: int
    apply_with_changes_at: int
    dealbreaker_cap: int


class ContactChanceRules(BaseModel):
    good_min_score: int
    good_max_days: int
    low_below_score: int
    low_after_days: int
    unknown_days: int
    referral_bonus_levels: int


class ScoringConfig(BaseModel):
    version: str
    weights: dict[str, float]
    verdict: VerdictRules
    contact_chance: ContactChanceRules


@cache
def scoring_config() -> ScoringConfig:
    with open(CONFIG_DIR / "scoring.toml", "rb") as f:
        return ScoringConfig.model_validate(tomllib.load(f))


class TailoringRules(BaseModel):
    """Thresholds and word lists for the tailored-CV rules checklist (config/tailoring.toml)."""

    headline: dict[str, int]
    profile: dict[str, int]
    junior: dict
    built: dict
    ai_dev: dict
    trim: dict = {}      # {"topics": {name: [phrases]}}: see "Used only to decide which bullets to cut last"


@cache
def tailoring_rules() -> TailoringRules:
    with open(CONFIG_DIR / "tailoring.toml", "rb") as f:
        return TailoringRules.model_validate(tomllib.load(f))


class InsightConfig(BaseModel):
    """Thresholds for the Stats screen (config/insight.toml)."""

    outcomes: dict[str, int]
    stuck: dict[str, float]
    attention: dict[str, int] = {"idle_gap_minutes": 10, "target_minutes": 3, "min_jobs": 5}


@cache
def insight_config() -> InsightConfig:
    with open(CONFIG_DIR / "insight.toml", "rb") as f:
        return InsightConfig.model_validate(tomllib.load(f))


class PersonalRules(BaseModel):
    """Your own tailoring rules, kept in private/cv_rules.toml (CV details never go in shared code).

    All optional: without the file, tailoring follows only the general rules.
    """

    degree_sentence: str = ""          # how to describe a missing degree, positively, in your words
    keep_near_top: list[str] = []      # project keys to keep near the top for AI or support roles
    never_trim: list[str] = []         # project keys whose bullets are never cut to fit two pages
    trim_first: list[str] = []         # project keys whose bullets are cut first


def personal_rules(root: Path) -> PersonalRules:
    path = root / "cv_rules.toml"
    if not path.is_file():
        return PersonalRules()
    with open(path, "rb") as f:
        return PersonalRules.model_validate(tomllib.load(f))


@cache
def title_suffixes() -> tuple[re.Pattern[str], ...]:
    """Regular expressions for clutter at the end of a job title (config/title_suffixes.txt)."""
    return tuple(re.compile(line, re.IGNORECASE) for line in _lines("title_suffixes.txt"))


@cache
def weak_evidence_words() -> re.Pattern[str]:
    """One pattern for the words in config/weak_evidence.txt (whole words, any case)."""
    words = sorted(_lines("weak_evidence.txt"), key=len, reverse=True)
    return re.compile(r"\b(?:" + "|".join(re.escape(w) for w in words) + r")\b", re.IGNORECASE)
