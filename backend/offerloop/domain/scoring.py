"""The match score, verdict and contact-chance estimate, all calculated in code.

Claude only labels each requirement (met / partial / missing, and which
part it belongs to). The numbers come from here and from config/scoring.toml,
so the same requirements always give the same score.
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel

from ..ai.schema import Requirement
from ..config import ScoringConfig

Verdict = Literal["Apply", "Apply with changes", "Skip"]
Chance = Literal["Low", "Fair", "Good"]

STATUS_VALUE = {"met": 1.0, "partial": 0.5, "missing": 0.0}
PART_LABELS = {
    "must": "Must-have requirements",
    "experience": "Experience level",
    "location_eligibility": "Location, work type and eligibility",
    "nice": "Nice-to-haves",
}


class PartScore(BaseModel):
    part: str
    label: str
    items: int
    average: float        # 0 to 1
    base_weight: float    # from config
    weight: float         # after sharing out the weight of empty parts
    points: float         # average x weight


class Score(BaseModel):
    total: int            # 0 to 100, rounded
    uncapped: int         # before the dealbreaker cap
    parts: list[PartScore]
    dealbreakers: list[str]
    verdict: Verdict
    weights_version: str


def score_requirements(requirements: list[Requirement], config: ScoringConfig) -> Score:
    by_part: dict[str, list[float]] = {part: [] for part in config.weights}
    for req in requirements:
        # Categories without a weight in scoring.toml (duties) are collected but not counted below.
        by_part.setdefault(req.category, []).append(STATUS_VALUE[req.status])

    # Share out the weight of parts the advert says nothing about, in
    # proportion to the other parts' weights. Example: no nice-to-haves (15)
    # leaves 85 points over must (50), experience (20) and location (15), so
    # must-haves become worth 50 / 85 x 100 = 58.8.
    present = {part: w for part, w in config.weights.items() if by_part.get(part)}
    present_total = sum(present.values())

    parts: list[PartScore] = []
    for part, base in config.weights.items():
        values = by_part.get(part, [])
        weight = base / present_total * 100 if part in present and present_total else 0.0
        average = sum(values) / len(values) if values else 0.0
        parts.append(
            PartScore(part=part, label=PART_LABELS.get(part, part), items=len(values), average=round(average, 3),
                      base_weight=base, weight=round(weight, 2), points=round(average * weight, 2))
        )

    uncapped = round(sum(p.points for p in parts))
    # Only scored parts can be dealbreakers: a duty (not scored) never caps the score.
    dealbreakers = [r.text for r in requirements if r.dealbreaker and r.category in config.weights]
    rules = config.verdict
    total = min(uncapped, rules.dealbreaker_cap) if dealbreakers else uncapped

    verdict: Verdict
    if dealbreakers or total < rules.apply_with_changes_at:
        verdict = "Skip"
    elif total < rules.apply_at:
        verdict = "Apply with changes"
    else:
        verdict = "Apply"
    return Score(total=total, uncapped=uncapped, parts=parts, dealbreakers=dealbreakers, verdict=verdict,
                 weights_version=config.version)


def verdict_sentence(score: Score, top_strength: str, top_gap: str) -> str:
    """One plain sentence. Built by code, so it can never disagree with the verdict."""
    if score.dealbreakers:
        return f"The advert requires {score.dealbreakers[0]}, and your facts don't show it."
    if not any(p.items for p in score.parts):
        return "The advert doesn't list clear requirements, so there's little to judge on."
    sentence = top_strength.strip().rstrip(".")
    sentence = sentence[:1].upper() + sentence[1:] if sentence else "Some match"
    if top_gap.strip():
        sentence += f"; {top_gap.strip().rstrip('.')}"
    return sentence + "."


def contact_chance(score: Score, days_since_posted: int | None, has_referral: bool, config: ScoringConfig) -> Chance:
    """Low / Fair / Good. A rough estimate from simple rules; never a percentage.

    Why no percentage: there is no data yet to back one. From Phase 3, once 20+
    applications have an outcome, the real response rate is shown alongside.
    """
    rules = config.contact_chance
    days = rules.unknown_days if days_since_posted is None else days_since_posted
    levels: list[Chance] = ["Low", "Fair", "Good"]

    if score.dealbreakers or score.total < rules.low_below_score or days > rules.low_after_days:
        level = 0
    elif score.total >= rules.good_min_score and days <= rules.good_max_days:
        level = 2
    else:
        level = 1
    if has_referral:
        level = min(level + rules.referral_bonus_levels, 2)
    return levels[level]
