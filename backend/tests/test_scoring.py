import pytest

from offerloop.ai.schema import Requirement
from offerloop.config import scoring_config
from offerloop.domain.scoring import contact_chance, score_requirements, verdict_sentence

CONFIG = scoring_config()


def req(category: str, status: str, dealbreaker: bool = False, text: str = "x") -> Requirement:
    return Requirement(
        id="r", text=text, category=category, status=status, evidence_fact_ids=[], evidence_note="",
        dealbreaker=dealbreaker, gap_type="none", suggested_fix="",
    )


def test_everything_met_is_100():
    reqs = [req("must", "met"), req("experience", "met"), req("location_eligibility", "met"), req("nice", "met")]
    score = score_requirements(reqs, CONFIG)
    assert score.total == 100 and score.verdict == "Apply"


def test_part_score_is_average_times_weight():
    # must: (1 + 0.5 + 0) / 3 = 0.5 -> 25 of 50; the other parts fully met: 20 + 15 + 15.
    reqs = [req("must", "met"), req("must", "partial"), req("must", "missing"),
            req("experience", "met"), req("location_eligibility", "met"), req("nice", "met")]
    score = score_requirements(reqs, CONFIG)
    assert score.total == 75
    must = next(p for p in score.parts if p.part == "must")
    assert must.points == 25.0 and must.items == 3


def test_empty_parts_share_their_weight_in_proportion():
    # No nice-to-haves and no location items: 70 points left over must (50) and experience (20).
    reqs = [req("must", "met"), req("experience", "missing")]
    score = score_requirements(reqs, CONFIG)
    must = next(p for p in score.parts if p.part == "must")
    assert must.weight == pytest.approx(71.43, abs=0.01)  # 50 / 70 x 100
    assert score.total == 71


def test_same_input_same_score():
    reqs = [req("must", "partial"), req("nice", "met"), req("experience", "missing")]
    assert score_requirements(reqs, CONFIG) == score_requirements(list(reqs), CONFIG)


def test_dealbreaker_caps_at_40_and_skips():
    reqs = [req("must", "met"), req("must", "missing", dealbreaker=True, text="a BSc in Computer Science"),
            req("experience", "met"), req("nice", "met"), req("location_eligibility", "met")]
    score = score_requirements(reqs, CONFIG)
    assert score.uncapped > 40 and score.total == 40
    assert score.verdict == "Skip"
    assert verdict_sentence(score, "strong match", "") == (
        "The advert requires a BSc in Computer Science, and your facts don't show it."
    )


@pytest.mark.parametrize(
    "must_statuses, verdict",
    [(["met"], "Apply"), (["met", "partial", "partial"], "Apply with changes"), (["missing", "partial"], "Skip")],
)
def test_verdict_thresholds(must_statuses, verdict):
    assert score_requirements([req("must", s) for s in must_statuses], CONFIG).verdict == verdict


def test_threshold_edges():
    # 70 exactly is Apply; 50 exactly is Apply with changes.
    seventy = [req("must", "met")] * 7 + [req("must", "missing")] * 3
    fifty = [req("must", "met")] * 1 + [req("must", "missing")] * 1
    assert score_requirements(seventy, CONFIG).verdict == "Apply"
    assert score_requirements(fifty, CONFIG).verdict == "Apply with changes"


def test_no_requirements():
    score = score_requirements([], CONFIG)
    assert score.total == 0 and score.verdict == "Skip"
    assert "doesn't list clear requirements" in verdict_sentence(score, "", "")


def test_verdict_sentence_combines_strength_and_gap():
    score = score_requirements([req("must", "met")], CONFIG)
    assert verdict_sentence(score, "strong React and API match", "no Docker shown") == (
        "Strong React and API match; no Docker shown."
    )


@pytest.mark.parametrize(
    "statuses, days, referral, chance",
    [
        (["met"], 2, False, "Good"),
        (["met"], 10, False, "Fair"),         # good score but not fresh
        (["met"], 30, False, "Low"),          # too old
        (["met"], None, False, "Fair"),       # unknown date counts as 14 days
        (["met", "missing"], 2, False, "Fair"),  # 50: fair
        (["missing"], 2, False, "Low"),
        (["missing"], 2, True, "Fair"),       # referral lifts one level
        (["met"], 10, True, "Good"),
    ],
)
def test_contact_chance(statuses, days, referral, chance):
    score = score_requirements([req("must", s) for s in statuses], CONFIG)
    assert contact_chance(score, days, referral, CONFIG) == chance


def test_duties_are_listed_but_not_scored():
    """Duties are mapped to evidence (shown as gaps) but scoring.toml gives them no weight."""
    with_duties = [req("must", "met"), req("duty", "missing"), req("duty", "missing", dealbreaker=True)]
    score = score_requirements(with_duties, CONFIG)
    assert score.total == 100
    assert score.dealbreakers == []  # a duty never caps the score
    assert "duty" not in {part.part for part in score.parts}
