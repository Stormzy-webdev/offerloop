"""The tailored-CV rules checklist (domain/rules.py), on the fictional demo person and advert."""

import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from offerloop.cv.facts import Fact, FactSet
from offerloop.domain.rules import check_rules
from offerloop.main import create_app
from offerloop.paths import DataPaths
from offerloop.tailoring import TailoredCV
from test_demo_fixture import _load_demo_module

FIXTURE = json.loads((Path(__file__).parent / "fixtures" / "fictional_cv.json").read_text(encoding="utf-8"))
FACTS = FactSet(facts=[Fact(**f) for f in FIXTURE["facts"]])


@pytest.fixture
def demo(tmp_path):
    job_id = _load_demo_module().load(tmp_path)
    with TestClient(create_app(paths=DataPaths(tmp_path))) as client:
        yield client, job_id


def rules(client, job_id) -> dict:
    return {r["id"]: r for r in client.get(f"/api/jobs/{job_id}").json()["rules"]}


def test_all_eight_rules_are_reported(demo):
    client, job_id = demo
    assert set(rules(client, job_id)) == {"headline_title", "headline_skills", "profile_length", "skills_short",
                                          "built_per_job", "numbers_kept", "ai_dev", "one_voice"}


def test_headline_rules_follow_your_decision(demo):
    client, job_id = demo
    before = rules(client, job_id)
    assert not before["headline_skills"]["ok"]          # your own headline names no skills
    tailored = client.get(f"/api/jobs/{job_id}").json()["tailored"]
    client.patch(f"/api/tailored/{tailored['id']}/headline", json={"action": "accept"})
    assert rules(client, job_id)["headline_skills"]["ok"]   # the suggestion names React, Python, FastAPI


def test_a_reworded_line_that_loses_a_number_is_flagged(demo):
    client, job_id = demo
    tailored = client.get(f"/api/jobs/{job_id}").json()["tailored"]
    assert rules(client, job_id)["numbers_kept"]["ok"]
    # l5 says "5 interns" where the facts say 3: override the block and the PDF would use it.
    client.patch(f"/api/tailored/{tailored['id']}/lines/l5", json={"action": "override"})
    flagged = rules(client, job_id)["numbers_kept"]
    assert not flagged["ok"] and "3" in flagged["detail"]


def test_ai_dev_rule_only_applies_when_the_advert_asks_for_it(demo):
    client, job_id = demo
    cv = TailoredCV(**client.get(f"/api/jobs/{job_id}").json()["tailored"])
    plain = {r.id: r for r in check_rules(cv, FACTS, "Junior Developer", "We use React.", "Junior Developer")}
    asking = {r.id: r for r in check_rules(cv, FACTS, "Junior Developer", "You will use Claude and LLM tools daily.", "Junior Developer")}
    assert plain["ai_dev"].ok and not asking["ai_dev"].ok
    assert "Claude Code" in asking["ai_dev"].detail


def test_junior_roles_keep_the_skills_list_short(demo):
    client, job_id = demo
    cv = TailoredCV(**client.get(f"/api/jobs/{job_id}").json()["tailored"])
    cv.lines = [line.model_copy(update={"section": "skills"}) for line in cv.lines[:6]]   # six skill groups
    result = {r.id: r for r in check_rules(cv, FACTS, "Junior Developer", "", "x")}
    assert not result["skills_short"].ok
    assert {r.id: r for r in check_rules(cv, FACTS, "Senior Developer", "", "x")}["skills_short"].ok


def test_first_person_is_flagged(demo):
    client, job_id = demo
    cv = TailoredCV(**client.get(f"/api/jobs/{job_id}").json()["tailored"])
    assert {r.id: r for r in check_rules(cv, FACTS, "Junior Developer", "", "x")}["one_voice"].ok
    profile = next(line for line in cv.lines if line.section == "profile")
    profile.text = profile.proposed_text = "I build web apps and my tests run in CI."
    profile.state = "accepted"
    flagged = {r.id: r for r in check_rules(cv, FACTS, "Junior Developer", "", "x")}["one_voice"]
    assert not flagged.ok and "I build web apps" in flagged.detail
