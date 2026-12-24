"""F12: job title clean-up, the headline-repeat check and the "sounds stronger than its facts" check.
Invented person (Harborlight fixture) and invented adverts only."""

import json
from pathlib import Path

from offerloop.cv.facts import Fact, FactSet
from offerloop.domain.checklist import build_checklist
from offerloop.domain.cvrules import check_cv
from offerloop.domain.title_clean import clean_title
from offerloop.exports import file_name
from offerloop.tailoring import TailoredCV

FIXTURES = Path(__file__).parent / "fixtures"
BASE = json.loads((FIXTURES / "harborlight_cv.json").read_text(encoding="utf-8"))["facts"]
EXTRA = [
    {"key": "skill.more", "kind": "skill", "label": "More", "items": ["Rust", "Kotlin"]},
    {"key": "edu.rust", "kind": "education", "name": "Rust Intro Course", "institution": "Online",
     "text": "Rust basics, completed online."},
    {"key": "extra.rust", "kind": "extra", "label": "Rust", "text": "Rust basics"},
]
FACTS = FactSet(facts=[Fact(**f) for f in BASE + EXTRA])
OK = {"ok": True, "problems": [], "flags": [], "found_in": []}


def cv_with(lines: list[tuple[str, str, list[str]]], headline: str = "Junior Developer – React") -> TailoredCV:
    return TailoredCV(
        id=1, job_id=1, analysis_id=1, fact_version_id=1, headline=headline, headline_check=OK, headline_state="accepted",
        updated_at="",
        lines=[{"id": f"l{n}", "section": section, "text": text, "proposed_text": text, "original_text": "Original wording.",
                "fact_ids": ids, "change_type": "unchanged", "reason": "", "state": "accepted", "check": OK}
               for n, (section, text, ids) in enumerate(lines, start=1)])


def checklist(cv, title="Junior Developer"):
    return {i.id: i for i in build_checklist(cv, FACTS, title, "", "x")}


# ---- titles ------------------------------------------------------------------------------------

def test_clutter_is_cut_from_the_end_of_a_title():
    assert clean_title("Junior Developer (Contract)") == "Junior Developer"
    assert clean_title("Junior C# Developer (AI Experience) - Hybrid") == "Junior C# Developer (AI Experience)"
    assert clean_title("Data Analyst – Remote") == "Data Analyst"
    assert clean_title("Support Engineer - Ref ABC0083") == "Support Engineer"
    assert clean_title("Developer (Hybrid) - Ref: 123") == "Developer"


def test_a_real_title_is_left_alone():
    for title in ["Full-Stack Developer", "Backend Developer - Payments", "Software Engineer (AI Experience)", ""]:
        assert clean_title(title) == title


def test_the_pdf_file_name_has_no_work_type_in_it():
    assert file_name("Thandi Mokoena", "Junior Developer - Hybrid") == "Thandi_Mokoena_CV_Junior_Developer.pdf"


def test_the_headline_only_has_to_contain_the_clean_title():
    headline = "Junior Developer – React, Python and FastAPI"
    assert "job title" not in " ".join(check_cv([], headline, FACTS, "Junior Developer - Hybrid"))
    assert "job title" in " ".join(check_cv([], "React developer", FACTS, "Junior Developer - Hybrid"))


# ---- a headline that repeats the title ---------------------------------------------------------

def test_a_skill_already_in_the_title_is_flagged_in_the_headline():
    cv = cv_with([], headline="React Developer – React, Python and FastAPI")
    repeat = checklist(cv, "React Developer")["headline_repeat"]
    assert not repeat.passed and "React is already in the job title" in repeat.detail and repeat.fix == "edit_headline"


def test_a_headline_with_new_skills_passes_the_repeat_check():
    cv = cv_with([], headline="React Developer – Python, FastAPI and PostgreSQL")
    assert checklist(cv, "React Developer")["headline_repeat"].passed


def test_the_repeat_check_ignores_clutter_in_the_title():
    cv = cv_with([], headline="Junior Developer – Python, FastAPI and PostgreSQL")
    assert checklist(cv, "Junior Developer - Hybrid")["headline_repeat"].passed


# ---- claims stronger than their facts ----------------------------------------------------------

def test_a_skill_backed_only_by_a_basics_fact_is_flagged_not_blocked():
    cv = cv_with([("experience", "Wrote Rust services for the support team.", ["edu.rust", "skill.more"])])
    weak = checklist(cv)["weak_evidence"]
    assert not weak.passed and "Rust is only backed by a basics-level fact" in weak.detail
    assert weak.line_id == "l1" and weak.fix == "open_line:l1"
    assert cv.lines[0].check.ok     # advice only: the line is not blocked


def test_a_skill_only_in_the_skills_list_is_flagged_on_a_bullet_but_not_in_the_skills_section():
    bullet = cv_with([("experience", "Built Kotlin apps for the team.", ["skill.more"])])
    assert "Kotlin is in your skills list, but no job or project shows you using it" in checklist(bullet)["weak_evidence"].detail
    skills_line = cv_with([("skills", "More: Rust, Kotlin", ["skill.more"])])
    assert checklist(skills_line)["weak_evidence"].passed


def test_a_skill_shown_in_a_job_or_project_is_not_flagged():
    cv = cv_with([("experience", "Wrote a FastAPI service with PostgreSQL that replaced a shared spreadsheet.", ["job.lantern.b2"]),
                  ("experience", "Built the Unity prototype with a 3D coin reward.", ["job.harbour.b2.b1"])])
    assert checklist(cv)["weak_evidence"].passed


def test_one_strong_fact_outweighs_a_basics_fact():
    strong = Fact(key="job.lantern.b9", kind="bullet", parent="job.lantern", text="Wrote Rust tooling that parses logs.")
    facts = FactSet(facts=[Fact(**f) for f in BASE + EXTRA] + [strong])
    cv = cv_with([("experience", "Wrote Rust tooling for logs.", ["job.lantern.b9", "edu.rust"])])
    result = {i.id: i for i in build_checklist(cv, facts, "Junior Developer", "", "x")}
    assert result["weak_evidence"].passed


def test_a_line_that_is_your_own_fact_wording_is_not_flagged():
    cv = cv_with([("experience", "Rust basics, completed online.", ["edu.rust"])])
    cv.lines[0].original_text = "Rust basics, completed online."
    assert checklist(cv)["weak_evidence"].passed
