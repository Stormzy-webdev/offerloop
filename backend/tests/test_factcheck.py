"""Fact check tests, using the fictional CV (backend/tests/fixtures/fictional_cv.json)."""

import json
from pathlib import Path

import pytest

from offerloop.cv.facts import Fact, FactSet
from offerloop.domain.factcheck import FactChecker, find_numbers

FIXTURE = json.loads((Path(__file__).parent / "fixtures" / "fictional_cv.json").read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def checker() -> FactChecker:
    extra = [{"key": "proj.secret", "kind": "project", "name": "Unapproved", "stack": ["Kubernetes"], "proposed": True}]
    return FactChecker(FactSet(facts=[Fact(**f) for f in FIXTURE["facts"] + extra]))


# The plan's examples, translated to the fictional person -------------------

def test_reworded_line_with_terms_from_its_facts_passes(checker):
    result = checker.check("Built a JWT-secured recipe app in React with search and tags", ["proj.recipes.b1"])
    assert result.ok, result.problems  # React comes from the project's stack (the parent)


def test_line_combining_two_facts_passes(checker):
    result = checker.check(
        "Led a team of 3 interns and built a React dashboard used by 40 dispatchers",
        ["job.lantern.b3", "job.lantern.b1"],
    )
    assert result.ok, result.problems


def test_invented_technology_and_number_are_blocked(checker):
    result = checker.check("Built Recipe Box in TypeScript and Next.js, used by 400 people", ["proj.recipes"])
    assert not result.ok
    joined = " ".join(result.problems)
    assert "TypeScript" in joined and "Next.js" in joined and "400" in joined


# Rules ---------------------------------------------------------------------

def test_unknown_fact_id_is_blocked(checker):
    assert "Unknown fact: job.ghost.b1" in checker.check("Did things", ["job.ghost.b1"]).problems


def test_line_without_fact_ids_is_blocked(checker):
    assert not checker.check("Did things", []).ok


def test_proposed_facts_cannot_be_used(checker):
    result = checker.check("Ran it on Kubernetes", ["proj.secret"])
    assert "Unknown fact: proj.secret" in result.problems


def test_aliases_count_as_the_same_term(checker):
    # Facts say "JavaScript" and "PostgreSQL"; the line says "JS" and "Postgres".
    result = checker.check("Uses JS and Postgres daily", ["skill.frontend", "job.lantern.b2"])
    assert result.ok, result.problems


def test_term_from_another_fact_is_blocked(checker):
    # MongoDB is a real fact (Recipe Box), but not of the line's fact.
    result = checker.check("Wrote a FastAPI service with MongoDB", ["job.lantern.b2"])
    assert any("MongoDB" in p for p in result.problems)


def test_number_variants(checker):
    assert checker.check("Sends a 5-day forecast to a Telegram group", ["proj.weather.b1"]).ok  # "5+" in the fact
    assert checker.check("Led a team of three interns", ["job.lantern.b3"]).ok  # "3" in the fact
    assert not checker.check("Led a team of 4 interns", ["job.lantern.b3"]).ok


def test_dates_must_match_the_facts(checker):
    assert checker.check("Junior Developer at Lantern Logistics since Mar 2024", ["job.lantern"]).ok
    assert not checker.check("Junior Developer at Lantern Logistics since Jan 2023", ["job.lantern"]).ok


def test_unknown_employer_or_name_is_blocked(checker):
    result = checker.check("Built a React dashboard at Coastal Bank", ["job.lantern.b1"])
    assert "'Coastal Bank' isn't in the facts this line uses (job.lantern.b1)." in result.problems


def test_names_from_the_facts_pass(checker):
    # Lantern Logistics comes from the bullet's parent job.
    assert checker.check("Built a React dashboard for Lantern Logistics dispatchers", ["job.lantern.b1"]).ok


def test_first_word_of_a_sentence_is_not_a_name(checker):
    result = checker.check("Wrote a FastAPI service. Replaced a shared spreadsheet with PostgreSQL.", ["job.lantern.b2"])
    assert result.ok, result.problems


def test_pitch_word_i_is_not_a_name(checker):
    assert checker.check("I built a recipe app with search, tags and JWT login.", ["proj.recipes.b1"]).ok


def test_common_words_are_not_mistaken_for_technologies(checker):
    # "express", "go" and "spring" in normal lowercase use are words, not Express / Go / Spring.
    result = checker.check("Helped the dispatch team go faster and express needs clearly", ["job.lantern.b1"])
    assert result.ok, result.problems


def test_longer_name_is_not_also_counted_as_the_shorter(checker):
    # Without longest-first matching, "React Native" would also produce a separate "React" problem.
    result = checker.check("Built apps in React Native", ["proj.weather.b1"])
    assert sum("React" in p for p in result.problems) == 1


def test_three_d_and_html5_are_not_numbers():
    assert find_numbers("3D scans, HTML5 and ES6") == set()
    assert find_numbers("over 300,000 visitors, 4.62 out of 5") == {"300000", "4.62", "5"}


def test_number_words_inside_product_names_are_not_numbers():
    assert find_numbers("3D: Three.js / React Three Fiber, Blender") == set()
    # A real count still is, also at the start of a sentence.
    assert find_numbers("Worked at Lantern Logistics. Three years of React, with two teams") == {"3", "2"}


def test_banned_words_flag_but_do_not_block(checker):
    result = checker.check("Spearheaded a React dashboard used by 40 dispatchers", ["job.lantern.b1"])
    assert result.ok
    assert result.flags == ["Uses the banned word 'spearheaded'."]


def test_pitch_can_use_the_whole_project(checker):
    pitch = "I built Recipe Box, a recipe app with search, tags and JWT login, using React, Node.js and MongoDB."
    assert not checker.check(pitch, ["proj.recipes"]).ok  # JWT is only in the project's bullet
    assert checker.check(pitch, ["proj.recipes"], with_children=True).ok


def test_every_fact_passes_against_itself(checker):
    # An unchanged line must never be blocked.
    for fact in checker.facts.values():
        text = fact.text or fact.name or fact.title
        if text:
            result = checker.check(text, [fact.key])
            assert result.ok, (fact.key, result.problems)


# Wrong citations and aliases (found while testing 1d with real jobs) --------

def test_true_claim_with_the_wrong_source_points_to_the_right_fact(checker):
    # FastAPI is true, but it's in job.lantern.b2, not the bullet this line cites.
    result = checker.check("Built a React dashboard backed by FastAPI", ["job.lantern.b1"])
    assert not result.ok
    hinted = {hint.key: hint.covers for hint in result.found_in}
    assert "FastAPI" in hinted["job.lantern.b2"]


def test_invented_claims_get_no_source_hint(checker):
    result = checker.check("Built a Kubernetes cluster", ["job.lantern.b1"])
    assert not result.ok and result.found_in == []  # Kubernetes is only in an unapproved fact


def test_short_form_in_brackets_matches_its_long_form():
    facts = FactSet(facts=[Fact(key="proj.desk", kind="project", name="Desk Helper",
                                stack=["TypeScript", "Model Context Protocol (MCP)"])])
    assert FactChecker(facts).check("Desk Helper: TypeScript and MCP", ["proj.desk"]).ok


def test_numbers_alone_never_suggest_a_source(checker):
    # "40" appears in another bullet, but a shared number is a coincidence.
    result = checker.check("Wrote a FastAPI service used by 40 people", ["job.lantern.b2"])
    assert not result.ok and result.found_in == []


def test_headline_may_name_the_advert_title_but_not_its_missing_tech():
    """Rule 2: the headline is the advert's job title plus skills you have (names_from = the title)."""
    checker = FactChecker(FactSet(facts=[Fact(**f) for f in FIXTURE["facts"]]))
    skills = [f["key"] for f in FIXTURE["facts"] if f["kind"] == "skill"]
    title = "Junior Full Stack Developer"
    assert not checker.check(f"{title}, React, Python", skills).ok             # without the title allowed
    assert checker.check(f"{title}, React, Python", skills, names_from=title).ok
    dotnet = checker.check("Junior .NET Developer, React", skills, names_from="Junior .NET Developer")
    assert not dotnet.ok and "'.NET'" in dotnet.problems[0]                   # tech in the title still checked


def test_skills_heading_is_a_label_not_a_claim(checker):
    """"Tools & Cloud:" must not be blocked for the word Cloud; a technology in the heading still is."""
    skills = [f["key"] for f in FIXTURE["facts"] if f["kind"] == "skill"]
    assert not checker.check("Tools & Cloud: React, Python", skills).ok                      # without the option
    assert checker.check("Tools & Cloud: React, Python", skills, free_label=True).ok
    blocked = checker.check("Kubernetes & Cloud: React, Python", skills, free_label=True)
    assert not blocked.ok and "'Kubernetes'" in blocked.problems[0]


def test_common_capitals_and_pronoun_one_are_not_claims(checker):
    """"CV" isn't a name, and "each one" isn't the number 1. A real count still is."""
    skills = [f["key"] for f in FIXTURE["facts"] if f["kind"] == "skill"]
    assert checker.check("Tailors a CV for each one of the jobs, in React", skills).ok
    assert checker.check("Built a PDF export and one of the React screens", skills).ok
    counted = checker.check("Built one React app with Python", skills)
    assert not counted.ok and "number 1" in counted.problems[0]
