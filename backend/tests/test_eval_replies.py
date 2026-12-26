"""A hand-written "known good" reply for every evaluation advert must pass everything the app checks.

This guards the rules, not Claude: if a rule change starts failing a CV we know is fine, a test goes red.
The negative tests at the bottom put one fault into a good reply, to show the checks really do catch things.
No Claude: replies come from the scripted engine. Adverts, people and replies are all invented.
"""

from __future__ import annotations

import importlib.util
import json
from pathlib import Path

import pytest

from offerloop.ai.schema import AnalysisReply
from offerloop.cv.facts import Fact, FactSet
from offerloop.domain.cvrules import check_reply, repair_reply
from offerloop.evals import accept_suggestions, person_facts
from test_analysis_flow import make_client, new_job, wait_for  # noqa: F401  (make_client is a fixture)
from test_one_shot_cv import ScriptedEngine

EVALS = Path(__file__).parent / "fixtures" / "evals"
ADVERTS = sorted(EVALS.glob("*.txt"))


def good_reply(stem: str) -> dict:
    return json.loads((EVALS / f"{stem}.reply.json").read_text(encoding="utf-8"))


def lines_of(reply: dict, section: str) -> list[dict]:
    return next(s for s in reply["tailored_cv"]["sections"] if s["name"] == section)["items"]


def problems(make_client, advert: Path, reply: dict) -> list[str]:
    """Everything the app would complain about for this reply, each starting with where it came from.

    "rule:" is check_reply (what triggers the retry), "repair:" is something code had to add back,
    "checklist:<id>:" is a failed "Before you send" item and "blocked:" is the fact check.
    """
    fact_list = person_facts(advert)
    facts = FactSet(facts=[Fact(**f) for f in fact_list])
    parsed = AnalysisReply.model_validate(reply)

    found = [f"rule: {text}" for text in check_reply(parsed, facts, parsed.job.title)]
    found += [f"repair: {note}" for note in repair_reply(parsed, facts)[1]]

    # The rest goes through the real app: paste, analyse, accept everything, read the Job screen.
    client = make_client(ScriptedEngine(reply), with_facts=False)
    assert client.put("/api/cv/facts", json={"facts": fact_list}).status_code == 200
    job_id = new_job(client, advert.read_text(encoding="utf-8"))
    result = wait_for(client, client.post(f"/api/jobs/{job_id}/analyse").json()["id"])
    assert result["status"] == "done", result
    view = accept_suggestions(client, job_id)   # the same step the live script takes

    found += [f"checklist:{item['id']}: {item['detail']}" for item in view["checklist"] if not item["passed"]]
    checks = [(line["text"], line["check"]) for line in view["tailored"]["lines"]]
    checks.append((view["tailored"]["headline"], view["tailored"]["headline_check"]))
    for text, check in checks:
        found += [f"blocked: {text}: {why}" for why in check["problems"]]
        found += [f"flag: {text}: {why}" for why in check["flags"]]   # banned words
    return found


@pytest.mark.parametrize("advert", ADVERTS, ids=lambda a: a.stem)
def test_the_known_good_reply_passes_every_check(make_client, advert):
    assert problems(make_client, advert, good_reply(advert.stem)) == []


@pytest.mark.parametrize("advert", ADVERTS, ids=lambda a: a.stem)
def test_the_known_good_reply_only_cites_facts_that_exist(advert):
    # The CV lines are covered by the fact check; this covers the requirements and projects around them.
    keys = {f["key"] for f in person_facts(advert)}
    reply = good_reply(advert.stem)
    cited = [k for r in reply["requirements"] for k in r["evidence_fact_ids"]]
    cited += reply["relevance_order"] + reply["project_order"] + [p["fact_id"] for p in reply["best_projects"]]
    assert set(cited) <= keys


def test_every_advert_has_a_reply_and_two_use_the_second_person():
    stems = {a.stem for a in ADVERTS}
    assert {p.name.removesuffix(".reply.json") for p in EVALS.glob("*.reply.json")} == stems
    people = json.loads((EVALS / "people.json").read_text(encoding="utf-8"))
    assert set(people) <= stems                                  # a typo here would silently use the default person
    assert sum(name == "tidewater_cv.json" for name in people.values()) >= 2


def test_the_live_script_runs_from_start_to_finish(tmp_path, monkeypatch):
    """The whole script with a fake engine, so a mistake in it never costs real Claude calls."""
    monkeypatch.delenv("OFFERLOOP_EXTRA_HOSTS", raising=False)   # the script gets no test-only exceptions
    path = Path(__file__).resolve().parents[2] / "scripts" / "eval_prompt.py"
    spec = importlib.util.spec_from_file_location("eval_prompt", path)
    script = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(script)
    monkeypatch.setattr(script.time, "sleep", lambda seconds: None)

    engine = ScriptedEngine(*[good_reply(a.stem) for a in ADVERTS])
    report = script.run_all(tmp_path, engine_factory=lambda: engine)
    assert [(r.advert, r.calls, r.hard_failures, r.blocked_lines) for r in report.rows] == [(a.stem, 1, 0, 0) for a in ADVERTS]
    assert len(list(tmp_path.iterdir())) == 3   # the table, the numbers and the full results


# ---- One fault at a time ----------------------------------------------------------------------

def _invented_technology(reply):
    lines_of(reply, "experience")[0]["text"] += " It runs on Kubernetes."


def _invented_number(reply):
    lines_of(reply, "experience")[0]["text"] += " Used by 900 people."


def _dropped_project(reply):
    items = lines_of(reply, "projects")
    items[:] = [i for i in items if not i["fact_ids"][0].startswith("proj.booking")]


def _first_person(reply):
    profile = lines_of(reply, "profile")[0]
    profile["text"] = "I moved from museum AR work into software and I enjoy building AI support tools in TypeScript and Python."


def _long_profile(reply):
    lines_of(reply, "profile")[0]["text"] += " Builds software and tests it with care." * 8


def _headline_without_the_title(reply):
    reply["tailored_cv"]["headline"] = "Software Developer – TypeScript, Node.js and Python"


def _no_claude_code(reply):
    for section in ("profile", "skills"):
        for line in lines_of(reply, section):
            line["text"] = line["text"].replace(", Claude Code", "").replace(" Builds with Claude Code.", "")


def _banned_word(reply):
    lines_of(reply, "experience")[0]["text"] = "Leveraged React to build a dashboard that 40 dispatchers use daily."


@pytest.mark.parametrize("fault, expected", [
    (_invented_technology, ["blocked:", "checklist:blocked_lines"]),
    (_invented_number, ["rule: The number 900", "checklist:blocked_lines"]),
    (_dropped_project, ["rule: Missing from the CV: Booking Platform", "repair:"]),
    (_first_person, ["rule: The profile uses", "checklist:one_voice"]),
    (_long_profile, ["rule: The profile is", "checklist:profile_length"]),
    (_headline_without_the_title, ["rule: The headline doesn't contain", "checklist:headline_title"]),
    (_no_claude_code, ["checklist:ai_dev"]),
    (_banned_word, ["flag:"]),
], ids=lambda value: value.__name__.strip("_") if callable(value) else "")
def test_one_fault_in_a_good_reply_is_caught(make_client, fault, expected):
    advert = EVALS / "1-harborlight-junior-ai.txt"
    reply = good_reply(advert.stem)
    fault(reply)
    found = problems(make_client, advert, reply)
    for start in expected:
        assert any(p.startswith(start) for p in found), (start, found)
