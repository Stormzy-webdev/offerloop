"""The "Before you send" checklist (domain/checklist.py), on the fictional demo person and advert."""

import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from offerloop.cv.facts import Fact, FactSet
from offerloop.domain.checklist import RULES, build_checklist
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


def items(client, job_id) -> dict:
    return {i["id"]: i for i in client.get(f"/api/jobs/{job_id}").json()["checklist"]}


def tailored_of(client, job_id) -> dict:
    return client.get(f"/api/jobs/{job_id}").json()["tailored"]


def check(cv, title="Junior Developer", advert="", own="x"):
    return {i.id: i for i in build_checklist(cv, FACTS, title, advert, own)}


def demo_cv(client, job_id) -> TailoredCV:
    return TailoredCV(**tailored_of(client, job_id))


def test_every_rule_appears_exactly_once(demo):
    client, job_id = demo
    listed = [i["id"] for i in client.get(f"/api/jobs/{job_id}").json()["checklist"]]
    assert listed == list(RULES)
    assert len(set(listed)) == len(listed)
    assert {i["severity"] for i in client.get(f"/api/jobs/{job_id}").json()["checklist"]} == {"fix", "check", "tip"}


def test_a_passing_item_has_no_detail_or_fix(demo):
    client, job_id = demo
    for item in items(client, job_id).values():
        if item["passed"]:
            assert item["detail"] == "" and item["fix"] is None


def test_headline_is_judged_as_it_stands_and_the_suggestion_is_offered_as_the_fix(demo):
    client, job_id = demo
    before = items(client, job_id)["headline_title"]
    assert not before["passed"] and before["fix"] == "accept_headline"      # your own headline lacks the title
    assert "Accept the suggested headline" in before["detail"]
    client.patch(f"/api/tailored/{tailored_of(client, job_id)['id']}/headline", json={"action": "accept"})
    after = items(client, job_id)
    assert after["headline_title"]["passed"] and after["headline_skills"]["passed"]   # no contradiction once accepted


def test_headline_with_no_suggestion_to_accept_says_edit(demo):
    client, job_id = demo
    cv = demo_cv(client, job_id)
    cv.headline = ""
    result = check(cv, own="Developer")
    assert not result["headline_title"].passed and result["headline_title"].fix == "edit_headline"


def test_a_reworded_line_that_loses_a_number_is_flagged(demo):
    client, job_id = demo
    tailored = tailored_of(client, job_id)
    assert items(client, job_id)["numbers_kept"]["passed"]
    # l5 says "5 interns" where the facts say 3: override the block and the PDF would use it.
    client.patch(f"/api/tailored/{tailored['id']}/lines/l5", json={"action": "override"})
    flagged = items(client, job_id)["numbers_kept"]
    assert not flagged["passed"] and "3" in flagged["detail"] and flagged["fix"] == "open_line:l5"


def test_ai_dev_only_applies_when_the_advert_asks_for_it(demo):
    client, job_id = demo
    cv = demo_cv(client, job_id)
    assert check(cv, advert="We use React.")["ai_dev"].passed
    asking = check(cv, advert="You will use Claude and LLM tools daily.")["ai_dev"]
    assert not asking.passed and "Claude Code" in asking.detail


def test_junior_roles_keep_the_skills_list_short(demo):
    client, job_id = demo
    cv = demo_cv(client, job_id)
    cv.lines = [line.model_copy(update={"section": "skills", "state": "accepted"}) for line in cv.lines[:6]]   # six skill groups
    assert not check(cv, "Junior Developer")["skills_short"].passed
    assert check(cv, "Senior Developer")["skills_short"].passed


def test_first_person_is_flagged_with_its_line(demo):
    client, job_id = demo
    cv = demo_cv(client, job_id)
    assert check(cv)["one_voice"].passed
    profile = next(line for line in cv.lines if line.section == "profile")
    profile.text = profile.proposed_text = "I build web apps and my tests run in CI."
    profile.state = "accepted"
    profile.check = profile.check.model_copy(update={"ok": True})
    flagged = check(cv)["one_voice"]
    assert not flagged.passed and "I build web apps" in flagged.detail and flagged.fix == f"open_line:{profile.id}"


def test_a_pending_first_person_suggestion_is_not_judged_until_accepted(demo):
    client, job_id = demo
    cv = demo_cv(client, job_id)
    profile = next(line for line in cv.lines if line.section == "profile")
    profile.text = profile.proposed_text = "I build web apps and my tests run in CI."
    profile.state = "proposed"
    profile.check = profile.check.model_copy(update={"ok": True})
    result = check(cv)
    assert result["one_voice"].passed          # as it stands, the PDF uses your original profile
    assert not result["unreviewed"].passed and result["unreviewed"].fix == "accept_all"


def test_a_blocked_profile_is_blamed_on_the_fact_check_not_on_its_length(demo):
    client, job_id = demo
    cv = demo_cv(client, job_id)
    profile = next(line for line in cv.lines if line.section == "profile")
    profile.original_text = "word " * 90                       # the long original the PDF falls back to
    profile.check = profile.check.model_copy(update={"ok": False, "problems": ["'Kubernetes' isn't in the facts for this line."]})
    profile.override_at = None
    result = check(cv)
    assert result["profile_length"].passed                     # not blamed for the fallback's length
    blocked = result["profile_blocked"]
    assert not blocked.passed and "blocked by the fact check" in blocked.detail and "Kubernetes" in blocked.detail
    assert blocked.line_id == profile.id and blocked.fix.startswith(("open_line:", "add_source:"))
    assert result["blocked_lines"].line_id != profile.id       # the profile is reported once, not twice


def test_a_blocked_profile_offers_add_source_when_another_fact_says_it(demo):
    client, job_id = demo
    cv = demo_cv(client, job_id)
    profile = next(line for line in cv.lines if line.section == "profile")
    from offerloop.domain.factcheck import SourceHint
    profile.check = profile.check.model_copy(update={"ok": False, "problems": ["'React' isn't in the facts for this line."],
                                                     "found_in": [SourceHint(key="skills.frontend", label="Skills", covers=["React"])]})
    assert check(cv)["profile_blocked"].fix == f"add_source:{profile.id}:skills.frontend"


def test_other_blocked_lines_are_counted_once(demo):
    client, job_id = demo
    cv = demo_cv(client, job_id)
    result = check(cv)
    blocked = [line for line in cv.lines if line.blocked and line.section != "profile"]
    assert (not result["blocked_lines"].passed) == bool(blocked)
    if blocked:
        assert result["blocked_lines"].line_id == blocked[0].id


class _Export:
    def __init__(self, pages=2, fill=0.3, ok=True):
        self.pages, self.last_page_fill = pages, fill
        self.readability = type("R", (), {"ok": ok, "problems": ["The text order is odd."]})()


def test_pdf_items_come_from_the_last_export(demo):
    client, job_id = demo
    cv = demo_cv(client, job_id)
    none = {i.id: i for i in build_checklist(cv, FACTS, "Junior Developer", "", "x", None)}
    assert none["page_fill"].passed and none["readability"].passed
    half = {i.id: i for i in build_checklist(cv, FACTS, "Junior Developer", "", "x", _Export(2, 0.3, ok=False))}
    assert not half["page_fill"].passed and half["page_fill"].fix == "fit_one_page" and "30%" in half["page_fill"].detail
    assert not half["readability"].passed and "text order" in half["readability"].detail
    full = {i.id: i for i in build_checklist(cv, FACTS, "Junior Developer", "", "x", _Export(2, 0.9))}
    assert full["page_fill"].passed


def test_a_missing_project_can_be_added_back(demo):
    client, job_id = demo
    cv = demo_cv(client, job_id)
    cv.lines = [line for line in cv.lines if line.section != "projects"]
    missing = check(cv)["missing_entry"]
    assert not missing.passed and missing.fix.startswith("add_back:")
