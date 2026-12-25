"""The whole analyse flow through the API, with a fake engine (no Claude calls)."""

import json
import threading
import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from test_schema import valid_reply

from offerloop.ai.engine import AIError, EngineReply
from offerloop.main import create_app

FIXTURE = json.loads((Path(__file__).parent / "fixtures" / "fictional_cv.json").read_text(encoding="utf-8"))


class FakeEngine:
    """Returns queued-up results in order; records how often it was called."""

    name = "fake"

    def __init__(self, results: list, gate: threading.Event | None = None):
        self.results = list(results)
        self.calls = 0
        self.gate = gate  # when set, run() waits for it (to test queueing and cancel)

    def run(self, prompt, cancel):
        self.calls += 1
        if self.gate is not None:
            while not self.gate.is_set():
                if cancel.wait(0.05):
                    raise AIError("cancelled", "Analysis cancelled.")
        result = self.results.pop(0)
        if isinstance(result, AIError):
            raise result
        return EngineReply(data=result, raw_output=json.dumps(result))


@pytest.fixture
def make_client(paths):
    clients = []

    def _make(engine: FakeEngine, with_facts: bool = True) -> TestClient:
        client = TestClient(create_app(paths, engine_factory=lambda: engine))
        client.__enter__()
        clients.append(client)
        if with_facts:
            client.put("/api/cv/facts", json={"facts": FIXTURE["facts"]})
        return client

    yield _make
    for c in clients:
        c.__exit__(None, None, None)


def wait_for(client: TestClient, analysis_id: int, statuses=("done", "failed", "cancelled")) -> dict:
    for _ in range(100):
        body = client.get(f"/api/analyses/{analysis_id}").json()
        if body["status"] in statuses:
            return body
        time.sleep(0.05)
    raise AssertionError(f"analysis {analysis_id} stuck in {body['status']}")


def new_job(client: TestClient, text: str = "Junior Developer at Acme. React required.") -> int:
    return client.post("/api/jobs", json={"raw_text": text}).json()["job"]["id"]


def test_job_text_is_saved_before_any_analysis(make_client):
    client = make_client(FakeEngine([]))
    job_id = new_job(client, "Some advert")
    body = client.get(f"/api/jobs/{job_id}").json()
    assert body["job"]["raw_text"] == "Some advert"
    assert body["analysis"] is None
    assert body["freshness"]["label"] == "Unknown"


def test_analysis_runs_and_counts_one_call(make_client):
    engine = FakeEngine([valid_reply()])
    client = make_client(engine)
    analysis = client.post(f"/api/jobs/{new_job(client)}/analyse").json()
    done = wait_for(client, analysis["id"])
    assert done["status"] == "done"
    assert done["reply"]["job"]["company"] == "Acme"
    assert client.get("/api/usage").json()["used_today"] == 1


def test_same_text_uses_the_cache(make_client):
    engine = FakeEngine([valid_reply()])
    client = make_client(engine)
    first = client.post(f"/api/jobs/{new_job(client, 'Same advert')}/analyse").json()
    wait_for(client, first["id"])
    # Different spacing and case: still the same job text once normalised.
    second = client.post(f"/api/jobs/{new_job(client, '  SAME   advert ')}/analyse").json()
    assert second["status"] == "done" and second["engine"] == "cache"
    assert engine.calls == 1


def test_new_cv_version_misses_the_cache(make_client):
    engine = FakeEngine([valid_reply(), valid_reply()])
    client = make_client(engine)
    wait_for(client, client.post(f"/api/jobs/{new_job(client, 'Advert')}/analyse").json()["id"])
    edited = [dict(f) for f in FIXTURE["facts"]]
    edited[0]["text"] += " Changed."
    client.put("/api/cv/facts", json={"facts": edited})
    wait_for(client, client.post(f"/api/jobs/{new_job(client, 'Advert')}/analyse").json()["id"])
    assert engine.calls == 2


def test_invalid_reply_is_retried_once_and_both_count(make_client):
    engine = FakeEngine([{"nonsense": True}, valid_reply()])
    client = make_client(engine)
    done = wait_for(client, client.post(f"/api/jobs/{new_job(client)}/analyse").json()["id"])
    assert done["status"] == "done"
    assert engine.calls == 2
    assert client.get("/api/usage").json()["used_today"] == 2


def test_two_invalid_replies_fail_with_manual_hint(make_client):
    client = make_client(FakeEngine([{"bad": 1}, {"bad": 2}]))
    done = wait_for(client, client.post(f"/api/jobs/{new_job(client)}/analyse").json()["id"])
    assert done["status"] == "failed" and done["error_kind"] == "invalid_reply"
    assert "Copy prompt" in done["error_text"]


def test_engine_errors_are_stored_in_plain_words(make_client):
    client = make_client(FakeEngine([AIError("usage_limit", "You've hit your Claude usage limit. It resets 3pm.")]))
    done = wait_for(client, client.post(f"/api/jobs/{new_job(client)}/analyse").json()["id"])
    assert done["error_kind"] == "usage_limit"
    assert "resets 3pm" in done["error_text"]


def test_daily_limit_blocks_before_calling(make_client):
    engine = FakeEngine([valid_reply()])
    client = make_client(engine)
    client.put("/api/settings", json={**client.get("/api/settings").json(), "daily_limit": 1})
    wait_for(client, client.post(f"/api/jobs/{new_job(client, 'one')}/analyse").json()["id"])
    response = client.post(f"/api/jobs/{new_job(client, 'two')}/analyse")
    assert response.status_code == 429
    assert "1 Claude calls" in response.json()["detail"]
    assert engine.calls == 1


def test_jobs_queue_one_at_a_time_and_queued_can_be_cancelled(make_client):
    gate = threading.Event()
    engine = FakeEngine([valid_reply(), valid_reply()], gate=gate)
    client = make_client(engine)
    first = client.post(f"/api/jobs/{new_job(client, 'first')}/analyse").json()
    second = client.post(f"/api/jobs/{new_job(client, 'second')}/analyse").json()
    wait_for(client, first["id"], statuses=("running",))
    assert [item["status"] for item in client.get("/api/queue").json()] == ["running", "queued"]

    cancelled = client.post(f"/api/analyses/{second['id']}/cancel").json()
    assert cancelled["status"] == "cancelled"
    gate.set()
    assert wait_for(client, first["id"])["status"] == "done"
    assert engine.calls == 1  # the cancelled one never ran


def test_running_analysis_can_be_cancelled(make_client):
    client = make_client(FakeEngine([valid_reply()], gate=threading.Event()))
    analysis = client.post(f"/api/jobs/{new_job(client)}/analyse").json()
    wait_for(client, analysis["id"], statuses=("running",))
    client.post(f"/api/analyses/{analysis['id']}/cancel")
    assert wait_for(client, analysis["id"])["status"] == "cancelled"


def test_double_click_does_not_queue_twice(make_client):
    gate = threading.Event()
    engine = FakeEngine([valid_reply()], gate=gate)
    client = make_client(engine)
    job_id = new_job(client)
    first = client.post(f"/api/jobs/{job_id}/analyse").json()
    again = client.post(f"/api/jobs/{job_id}/analyse").json()
    assert again["id"] == first["id"]
    gate.set()
    wait_for(client, first["id"])
    assert engine.calls == 1


def test_manual_reply_round_trip(make_client):
    engine = FakeEngine([])
    client = make_client(engine)
    job_id = new_job(client, "A manual job advert")
    prompt = client.get(f"/api/jobs/{job_id}/manual-prompt").json()["text"]
    assert "A manual job advert" in prompt

    bad = client.post(f"/api/jobs/{job_id}/manual-reply", json={"text": "Sorry, no."})
    assert bad.status_code == 422

    pasted = "Here you go:\n```json\n" + json.dumps(valid_reply()) + "\n```"
    saved = client.post(f"/api/jobs/{job_id}/manual-reply", json={"text": pasted}).json()
    assert saved["engine"] == "manual" and saved["status"] == "done"
    assert engine.calls == 0
    assert client.get("/api/usage").json()["used_today"] == 0


def test_analyse_without_facts_explains_what_to_do(make_client):
    client = make_client(FakeEngine([]), with_facts=False)
    response = client.post(f"/api/jobs/{new_job(client)}/analyse")
    assert response.status_code == 409
    assert "master CV" in response.json()["detail"]


# ---- 1d: what the Job screen gets after an analysis -------------------------

def analysed_job(make_client, reply: dict | None = None, text: str = "Junior Developer at Acme. Posted 2 days ago."):
    # Twice: a reply that breaks a CV rule (e.g. a number your facts lack) is sent back once.
    client = make_client(FakeEngine([reply or valid_reply(), reply or valid_reply()]))
    job_id = new_job(client, text)
    wait_for(client, client.post(f"/api/jobs/{job_id}/analyse").json()["id"])
    return client, job_id, client.get(f"/api/jobs/{job_id}").json()


def test_job_view_has_score_freshness_and_extracted_fields(make_client):
    _, _, view = analysed_job(make_client)
    assert view["job"]["company"] == "Acme" and view["job"]["work_type"] == "hybrid"
    assert view["freshness"]["label"] == "New" and view["freshness"]["basis"] == "2 days ago"
    assert view["score"]["score"]["total"] == 100 and view["score"]["score"]["verdict"] == "Apply"
    assert view["score"]["sentence"] == "React match."
    assert view["score"]["contact_chance"] == "Good"


def test_hand_edits_are_not_overwritten_by_analysis(make_client):
    client = make_client(FakeEngine([valid_reply()]))
    job_id = new_job(client)
    client.patch(f"/api/jobs/{job_id}", json={"company": "Acme Holdings"})
    wait_for(client, client.post(f"/api/jobs/{job_id}/analyse").json()["id"])
    job = client.get(f"/api/jobs/{job_id}").json()["job"]
    assert job["company"] == "Acme Holdings" and job["user_edits"] == ["company"]


def with_lines(*items) -> dict:
    reply = valid_reply()
    reply["tailored_cv"]["sections"] = [{"name": "experience", "items": [
        {"fact_ids": ids, "text": text, "change_type": change, "reason": ""} for text, ids, change in items]}]
    return reply


def test_lines_are_fact_checked_and_unchanged_ones_preaccepted(make_client):
    reply = with_lines(
        ("Built a React dashboard that 40 dispatchers use daily to track deliveries.", ["job.lantern.b1"], "unchanged"),
        ("Built a React dashboard for 40 dispatchers", ["job.lantern.b1"], "shortened"),
        ("Built a Kubernetes platform for 400 dispatchers", ["job.lantern.b1"], "reworded"),
    )
    _, _, view = analysed_job(make_client, reply)
    # Only the experience lines: code also adds the projects back, as accepted lines of their own.
    lines = [ln for ln in view["tailored"]["lines"] if ln["section"] == "experience"]
    assert [ln["state"] for ln in lines] == ["accepted", "proposed", "proposed"]
    assert [ln["check"]["ok"] for ln in lines] == [True, True, False]
    assert lines[1]["original_text"].startswith("Built a React dashboard that 40")


def test_line_actions(make_client):
    reply = with_lines(
        ("Built a React dashboard for 40 dispatchers", ["job.lantern.b1"], "shortened"),
        ("Built a Kubernetes platform for 400 dispatchers", ["job.lantern.b1"], "reworded"),
    )
    client, job_id, view = analysed_job(make_client, reply)
    tid = view["tailored"]["id"]

    # A blocked line can't be accepted, and Accept all leaves it.
    assert client.patch(f"/api/tailored/{tid}/lines/l2", json={"action": "accept"}).status_code == 409
    result = client.post(f"/api/tailored/{tid}/accept-all").json()
    assert result["left_blocked"] == 1
    assert [ln["state"] for ln in result["tailored"]["lines"] if ln["section"] == "experience"] == ["accepted", "proposed"]

    # Editing re-runs the check; a passing edit can then be used.
    edited = client.patch(f"/api/tailored/{tid}/lines/l2", json={"action": "edit", "text": "Built a React dashboard used daily"}).json()
    assert edited["lines"][1]["state"] == "edited" and edited["lines"][1]["check"]["ok"]

    # Reject keeps the facts' own words.
    rejected = client.patch(f"/api/tailored/{tid}/lines/l1", json={"action": "reject"}).json()
    assert rejected["lines"][0]["text"].startswith("Built a React dashboard that 40 dispatchers use daily")


def test_override_unblocks_and_is_recorded(make_client):
    reply = with_lines(("Built a Kubernetes platform", ["job.lantern.b1"], "reworded"))
    client, job_id, view = analysed_job(make_client, reply)
    tid = view["tailored"]["id"]
    line = client.patch(f"/api/tailored/{tid}/lines/l1", json={"action": "override"}).json()["lines"][0]
    assert line["override_at"] and line["state"] == "accepted"
    assert "factcheck_override" in [e["type"] for e in client.get(f"/api/jobs/{job_id}/events").json()]


def test_questions_are_asked_once_and_yes_adds_a_fact(make_client):
    reply = valid_reply()
    reply["ask_user"] = [{"question": "Have you used Docker?", "why": "The advert wants it."}]
    client, job_id, view = analysed_job(make_client, reply)
    [question] = view["questions"]
    assert client.post(f"/api/fact-questions/{question['id']}/answer", json={"answer": "yes"}).status_code == 422
    added = client.post(f"/api/fact-questions/{question['id']}/answer",
                        json={"answer": "yes", "fact_text": "Used Docker for local development"}).json()
    assert added["new_fact_key"] == "extra.confirmed1"
    facts = client.get("/api/cv/facts").json()["version"]["facts"]
    assert any(f["text"] == "Used Docker for local development" for f in facts)
    # Answered: not shown again for this job.
    assert client.get(f"/api/jobs/{job_id}").json()["questions"] == []


def test_best_projects_flag_missing_links(make_client):
    reply = valid_reply()
    reply["best_projects"] = [{"fact_id": "proj.weather", "why": "Shows Python.", "pitch": "I built a Python bot."}]
    _, _, view = analysed_job(make_client, reply)
    [project] = view["best_projects"]
    assert project["no_link"] and project["name"] == "Weather Bot" and project["check"]["ok"]


def test_duplicate_warning_on_paste(make_client):
    client = make_client(FakeEngine([]))
    new_job(client, "Junior Developer at Acme. React and Python. Hybrid in Durban.")
    # The same text (spelled differently) opens the job already saved instead of making a copy.
    second = client.post("/api/jobs", json={"raw_text": "junior developer at ACME -- react and python; hybrid in durban"}).json()
    assert second["already_saved"] and second["job"]["id"] == 1
    # A slightly different advert is saved, with a warning.
    third = client.post("/api/jobs", json={"raw_text": "Junior Developer at Acme. React and Python. Hybrid in Durban. Closes 5 May."}).json()
    assert not third["already_saved"] and third["duplicates"]


def test_add_source_unblocks_a_miscited_line(make_client):
    reply = with_lines(("Built a React dashboard backed by FastAPI", ["job.lantern.b1"], "reworded"))
    client, job_id, view = analysed_job(make_client, reply)
    tid, line = view["tailored"]["id"], view["tailored"]["lines"][0]
    assert not line["check"]["ok"]
    assert "job.lantern.b2" in [hint["key"] for hint in line["check"]["found_in"]]

    fixed = client.patch(f"/api/tailored/{tid}/lines/l1", json={"action": "add_source", "text": "job.lantern.b2"}).json()
    assert fixed["lines"][0]["check"]["ok"]
    assert fixed["lines"][0]["fact_ids"] == ["job.lantern.b1", "job.lantern.b2"]
    assert fixed["lines"][0]["state"] == "proposed"  # still needs your accept
    assert "source_added" in [e["type"] for e in client.get(f"/api/jobs/{job_id}/events").json()]
    bad = client.patch(f"/api/tailored/{tid}/lines/l1", json={"action": "add_source", "text": "no.such.fact"})
    assert bad.status_code == 409


def test_at_most_two_questions_per_job(make_client):
    reply = valid_reply()
    reply["ask_user"] = [{"question": f"Have you used tool {n}?", "why": "Asked."} for n in range(4)]
    _, _, view = analysed_job(make_client, reply)
    assert len(view["questions"]) == 2


def test_job_list_shows_each_jobs_score(make_client):
    client, job_id, _ = analysed_job(make_client)
    other = new_job(client, "Data Analyst at Bayside. SQL required.")
    rows = {row["job"]["id"]: row for row in client.get("/api/jobs").json()}
    assert rows[job_id]["score"] == 100 and rows[job_id]["verdict"] == "Apply"
    assert rows[other]["score"] is None


def test_a_newer_master_cv_flags_the_analysis(make_client):
    client, job_id, _ = analysed_job(make_client)
    assert client.get(f"/api/jobs/{job_id}").json()["cv_changed"] is False
    edited = [dict(f) for f in FIXTURE["facts"]]
    edited[0]["text"] = edited[0].get("text", "") + " Also enjoys pairing."
    client.put("/api/cv/facts", json={"facts": edited})  # saves a new version
    assert client.get(f"/api/jobs/{job_id}").json()["cv_changed"] is True


def test_cv_change_banner_says_what_changed_and_can_be_dismissed(make_client):
    client, job_id, _ = analysed_job(make_client)
    edited = [dict(f) for f in FIXTURE["facts"]]
    edited[0]["text"] = edited[0].get("text", "") + " Also enjoys pairing."
    client.put("/api/cv/facts", json={"facts": edited})
    view = client.get(f"/api/jobs/{job_id}").json()
    assert view["cv_changed"] and view["cv_changes"] and "changed" in view["cv_changes"][0]
    cited = {key for line in view["tailored"]["lines"] for key in line["fact_ids"]}
    assert view["cv_changes_touch_cv"] is (edited[0]["key"] in cited)   # only facts the CV used count

    # Changing a fact the tailored CV does use is flagged as touching it.
    used = next(f for f in edited if f["key"] in cited and f["kind"] == "bullet")
    used["text"] += " (updated)"
    client.put("/api/cv/facts", json={"facts": edited})
    assert client.get(f"/api/jobs/{job_id}").json()["cv_changes_touch_cv"] is True

    client.post(f"/api/jobs/{job_id}/cv-change/dismiss")
    assert client.get(f"/api/jobs/{job_id}").json()["cv_changed"] is False

    edited[0]["text"] += " More."
    client.put("/api/cv/facts", json={"facts": edited})   # a newer edit shows the banner again
    assert client.get(f"/api/jobs/{job_id}").json()["cv_changed"] is True


def test_reanalysing_keeps_the_decisions_you_already_made(make_client):
    reply = with_lines(
        ("Built a React dashboard used daily", ["job.lantern.b1"], "reworded"),
        ("Wrote a FastAPI service backed by PostgreSQL", ["job.lantern.b2"], "reworded"),
    )
    client = make_client(FakeEngine([reply, reply]))
    job_id = new_job(client, "Junior Developer at Acme. Posted 2 days ago.")
    wait_for(client, client.post(f"/api/jobs/{job_id}/analyse").json()["id"])
    first = client.get(f"/api/jobs/{job_id}").json()["tailored"]
    accepted, kept = first["lines"][0]["id"], first["lines"][1]["id"]
    client.patch(f"/api/tailored/{first['id']}/lines/{accepted}", json={"action": "accept"})
    client.patch(f"/api/tailored/{first['id']}/lines/{kept}", json={"action": "reject"})

    # A new Master CV version makes the second analysis a fresh one (not served from the cache).
    edited = [dict(f) for f in FIXTURE["facts"]]
    edited[0]["text"] = edited[0].get("text", "") + " Also enjoys pairing."
    client.put("/api/cv/facts", json={"facts": edited})
    wait_for(client, client.post(f"/api/jobs/{job_id}/analyse").json()["id"])

    second = client.get(f"/api/jobs/{job_id}").json()["tailored"]
    assert second["id"] != first["id"]
    states = {line["proposed_text"]: line["state"] for line in second["lines"]}
    assert states["Built a React dashboard used daily"] == "accepted"
    assert states["Wrote a FastAPI service backed by PostgreSQL"] == "rejected"


def _reply_with_gaps(*gaps: tuple[str, str]) -> dict:
    """The minimal reply plus real-gap requirements: (text, category) pairs."""
    reply = valid_reply()
    for number, (text, category) in enumerate(gaps, start=2):
        reply["requirements"].append({
            "id": f"r{number}", "text": text, "category": category, "status": "missing", "evidence_fact_ids": [],
            "evidence_note": "", "dealbreaker": False, "gap_type": "real_gap", "suggested_fix": "",
        })
    return reply


def test_skill_gaps_count_jobs_and_group_spellings(make_client):
    client = make_client(FakeEngine([
        _reply_with_gaps(("TypeScript", "must"), ("Docker", "nice"), ("Based in Cape Town", "location_eligibility")),
        _reply_with_gaps(("TypeScript (strict mode)", "nice")),
    ]))
    for text in ("Junior Developer at Acme. Needs TypeScript.", "Web Developer at Bayside. Wants TypeScript too."):
        job_id = new_job(client, text)
        wait_for(client, client.post(f"/api/jobs/{job_id}/analyse").json()["id"])

    gaps = {g["name"].lower(): g for g in client.get("/api/insights/gaps").json()}
    assert gaps["typescript"]["jobs"] == 2 and gaps["typescript"]["must_jobs"] == 1   # both spellings, one group
    assert gaps["docker"]["jobs"] == 1 and gaps["docker"]["must_jobs"] == 0
    assert not any("cape town" in name for name in gaps)       # a location isn't a skill you can add
    assert list(gaps)[0] == "typescript"                       # the most-asked first


def test_a_repeated_heading_is_removed_from_a_bullet(make_client):
    reply = with_lines(("Junior Developer, Lantern Logistics (2024 - now): built a React dashboard used daily",
                        ["job.lantern", "job.lantern.b1"], "reworded"))
    _, _, view = analysed_job(make_client, reply)
    assert view["tailored"]["lines"][0]["text"] == "Built a React dashboard used daily"


def test_left_out_bullets_can_be_added_back_and_removed(make_client):
    client, job_id, view = analysed_job(make_client, with_lines(("Built a React dashboard used daily", ["job.lantern.b1"], "reworded")))
    left = {item["key"]: item for item in view["left_out"]}
    assert {"job.lantern.b2", "job.lantern.b3"} <= set(left)       # the job's other bullets
    assert "proj.weather.b1" not in left                             # code added the missing projects back (never drop a project)
    assert left["job.lantern.b2"]["owner_in_cv"] is True

    tid = view["tailored"]["id"]
    added = client.post(f"/api/tailored/{tid}/lines", json={"fact_key": "job.lantern.b2"}).json()
    line = next(ln for ln in added["lines"] if ln["fact_ids"] == ["job.lantern.b2"])
    assert line["state"] == "accepted" and line["change_type"] == "added"
    assert added["lines"].index(line) == 1                            # right after the job's other line
    assert "job.lantern.b2" not in {i["key"] for i in client.get(f"/api/jobs/{job_id}").json()["left_out"]}
    assert client.post(f"/api/tailored/{tid}/lines", json={"fact_key": "job.lantern.b2"}).status_code == 409

    assert client.delete(f"/api/tailored/{tid}/lines/l1").status_code == 409   # Claude's lines can't be removed
    removed = client.delete(f"/api/tailored/{tid}/lines/{line['id']}").json()
    assert not any(ln["fact_ids"] == ["job.lantern.b2"] for ln in removed["lines"])


def test_a_plain_yes_is_not_saved_as_a_fact(make_client):
    reply = valid_reply()
    reply["ask_user"] = [{"question": "Have you written a README for any of your projects?", "why": "Docs"}]
    client, job_id, view = analysed_job(make_client, reply)
    question = view["questions"][0]
    for text in ("Yes", "yes i have", "Did it"):
        assert client.post(f"/api/fact-questions/{question['id']}/answer", json={"answer": "yes", "fact_text": text}).status_code == 422
    ok = client.post(f"/api/fact-questions/{question['id']}/answer",
                     json={"answer": "yes", "fact_text": "Wrote the README for each of my GitHub projects"})
    assert ok.status_code == 200


def test_a_reworded_question_you_answered_is_not_asked_again(make_client):
    first = valid_reply()
    first["ask_user"] = [{"question": "Have you written documentation, such as a README or a how-to guide, for your projects?", "why": ""}]
    again = valid_reply()
    again["ask_user"] = [{"question": "Have you written documentation such as a README, API guide or how-to walkthrough for any of your projects?", "why": ""}]
    client = make_client(FakeEngine([first, again]))
    one = new_job(client, "Junior Developer at Acme. Docs matter here.")
    wait_for(client, client.post(f"/api/jobs/{one}/analyse").json()["id"])
    question = client.get(f"/api/jobs/{one}").json()["questions"][0]
    client.post(f"/api/fact-questions/{question['id']}/answer", json={"answer": "no"})

    two = new_job(client, "Web Developer at Bayside. Also wants documentation.")
    wait_for(client, client.post(f"/api/jobs/{two}/analyse").json()["id"])
    assert client.get(f"/api/jobs/{two}").json()["questions"] == []       # same question, other words


def test_answered_questions_are_sent_to_claude():
    from offerloop.ai.prompt import build_prompt
    from offerloop.cv.facts import Fact, FactSet
    prompt = build_prompt("An advert", FactSet(facts=[Fact(key="profile", kind="profile", text="Dev")]), "sonnet",
                          [("Have you used Docker?", "no")])
    assert "ALREADY ANSWERED" in prompt.user and "- Have you used Docker? -> no" in prompt.user
    assert "ALREADY ANSWERED" in prompt.system   # the rule that refers to it


# ---- Polish: an answer rewritten as a CV bullet ------------------------------------------

def _question(client, text="Have you written a README for any of your projects?"):
    reply = valid_reply()
    reply["ask_user"] = [{"question": text, "why": ""}]
    return reply


def test_polish_rewrites_in_cv_style_and_suggests_a_place(make_client):
    polished = {"text": "Wrote the README for Recipe Box, with setup steps.", "place": "proj.recipes"}
    client = make_client(FakeEngine([_question(client=None), polished]))
    job = new_job(client, "Junior Developer at Acme. Docs matter.")
    wait_for(client, client.post(f"/api/jobs/{job}/analyse").json()["id"])
    question = client.get(f"/api/jobs/{job}").json()["questions"][0]

    result = client.post(f"/api/fact-questions/{question['id']}/polish",
                         json={"text": "yes i wrote the readme for recipe box with setup steps"}).json()
    assert result["text"] == "Wrote the README for Recipe Box, with setup steps."
    assert result["place"] == "proj.recipes" and result["place_label"] == "Recipe Box"
    assert result["check"]["ok"], result["check"]["problems"]
    assert client.get("/api/usage").json()["used_today"] == 2     # the analysis and the polish

    # Saving it with the place makes it a bullet under that project, not a loose "Confirmed" line.
    key = client.post(f"/api/fact-questions/{question['id']}/answer",
                      json={"answer": "yes", "fact_text": result["text"], "place": result["place"]}).json()["new_fact_key"]
    assert key.startswith("proj.recipes.b")
    facts = {f["key"]: f for f in client.get("/api/cv/facts").json()["version"]["facts"]}
    assert facts[key]["kind"] == "bullet" and facts[key]["parent"] == "proj.recipes"


def test_polish_cannot_add_what_you_did_not_say(make_client):
    invented = {"text": "Wrote Kubernetes docs for 12 services.", "place": ""}
    client = make_client(FakeEngine([_question(client=None), invented]))
    job = new_job(client, "Junior Developer at Acme. Docs matter again.")
    wait_for(client, client.post(f"/api/jobs/{job}/analyse").json()["id"])
    question = client.get(f"/api/jobs/{job}").json()["questions"][0]
    result = client.post(f"/api/fact-questions/{question['id']}/polish", json={"text": "yes i wrote some docs"}).json()
    assert not result["check"]["ok"]
    problems = " ".join(result["check"]["problems"])
    assert "Kubernetes" in problems and "12" in problems


def test_polish_respects_the_daily_limit(make_client):
    client = make_client(FakeEngine([_question(client=None)]))
    job = new_job(client, "Junior Developer at Acme. Limits.")
    wait_for(client, client.post(f"/api/jobs/{job}/analyse").json()["id"])
    question = client.get(f"/api/jobs/{job}").json()["questions"][0]
    settings = client.get("/api/settings").json()
    client.put("/api/settings", json={**settings, "daily_limit": 1})
    response = client.post(f"/api/fact-questions/{question['id']}/polish", json={"text": "yes"})
    assert response.status_code == 409 and "calls" in response.json()["detail"]


def test_polish_prompt_avoids_cmd_special_characters():
    from offerloop.ai.polish import SYSTEM
    assert not any(ch in SYSTEM for ch in "&<>|^%")


def test_projects_can_be_moved_up_and_down(make_client):
    reply = valid_reply()
    reply["tailored_cv"]["sections"] = [{"name": "projects", "items": [
        {"fact_ids": ["proj.recipes.b1"], "text": "Built a recipe app.", "change_type": "unchanged", "reason": ""},
        {"fact_ids": ["proj.weather.b1"], "text": "Sends a forecast.", "change_type": "unchanged", "reason": ""},
    ]}]
    client, _, view = analysed_job(make_client, reply)
    tid = view["tailored"]["id"]
    order = lambda cv: [ln["fact_ids"][0] for ln in cv["lines"] if ln["section"] == "projects"]
    moved = client.post(f"/api/tailored/{tid}/projects/proj.weather/move", json={"direction": "up"}).json()
    assert order(moved) == ["proj.weather.b1", "proj.recipes.b1"]
    same = client.post(f"/api/tailored/{tid}/projects/proj.weather/move", json={"direction": "up"}).json()
    assert order(same) == ["proj.weather.b1", "proj.recipes.b1"]          # already first: nothing changes
    assert client.post(f"/api/tailored/{tid}/projects/proj.nope/move", json={"direction": "up"}).status_code == 409


def test_you_can_write_the_headline_yourself(make_client):
    client, _, view = analysed_job(make_client)
    tid = view["tailored"]["id"]
    edited = client.patch(f"/api/tailored/{tid}/headline",
                          json={"action": "edit", "text": "Junior Developer – React and Python"}).json()
    assert edited["headline"] == "Junior Developer – React and Python"
    assert edited["headline_state"] == "accepted" and edited["headline_check"]["ok"]
    blocked = client.patch(f"/api/tailored/{tid}/headline", json={"action": "edit", "text": "Junior Developer – Kubernetes"}).json()
    assert not blocked["headline_check"]["ok"]          # still fact-checked
    assert client.patch(f"/api/tailored/{tid}/headline", json={"action": "edit", "text": " "}).status_code == 409


def test_question_board_groups_rewordings_and_flags_thin_answers(make_client):
    """One row per question across jobs; an answer closes every rewording; a bare yes is flagged."""
    first, again = valid_reply(), valid_reply()
    first["ask_user"] = [{"question": "Have you used MS SQL Server or written T-SQL in a course or project?", "why": ""},
                         {"question": "Have you used Figma?", "why": ""}]
    again["ask_user"] = [{"question": "Have you used MS SQL Server or T-SQL in a course, project or job?", "why": ""}]
    client = make_client(FakeEngine([first, again]))
    for text in ("Junior Developer at Acme. SQL Server.", "Analyst at Harborlight Systems. T-SQL reports, Durban."):
        wait_for(client, client.post(f"/api/jobs/{new_job(client, text)}/analyse").json()["id"])

    board = client.get("/api/cv/questions").json()
    assert [q["asked"] for q in board["open"]] == [2, 1] and board["answered"] == {}

    sql = board["open"][0]
    for text in ("Yes, that was normal practice.", "yes"):
        assert client.post(f"/api/fact-questions/{sql['id']}/answer", json={"answer": "yes", "fact_text": text}).status_code == 422
    key = client.post(f"/api/fact-questions/{sql['id']}/answer",
                      json={"answer": "yes", "fact_text": "Wrote T-SQL reports in a course project"}).json()["new_fact_key"]
    board = client.get("/api/cv/questions").json()
    assert [q["question"] for q in board["open"]] == ["Have you used Figma?"]
    assert board["answered"][key] == {"question": sql["question"], "thin": False}

    version = client.get("/api/cv/facts").json()["version"]["id"]
    assert client.get(f"/api/cv/versions/{version}/changes").json() == ["New: Your answer: Wrote T-SQL reports in a course project"]

    # Older versions of the app saved a bare "Yes": those are flagged.
    facts = client.get("/api/cv/facts").json()["version"]["facts"]
    for fact in facts:
        if fact["key"] == key:
            fact["text"] = "Yes"
    client.put("/api/cv/facts", json={"facts": facts, "note": "test"})
    assert client.get("/api/cv/questions").json()["answered"][key]["thin"]


def test_skill_gaps_name_the_technology_you_do_not_show(make_client):
    def need(n, text, status="missing", gap="real_gap", category="must"):
        return {"id": f"r{n}", "text": text, "category": category, "status": status, "evidence_fact_ids": [],
                "evidence_note": "", "dealbreaker": False, "gap_type": gap, "suggested_fix": ""}
    one, two = valid_reply(), valid_reply()
    one["requirements"] = [need(1, "Containerisation (Docker/Kubernetes)"), need(2, "Exposure to Azure"),
                           need(3, "Solid understanding of teamwork"), need(4, "Degree in Computer Science"),
                           need(5, "React and Azure", "partial")]
    two["requirements"] = [need(1, "Azure is a plus", category="nice")]
    client = make_client(FakeEngine([one, two]))
    for text in ("Junior Developer at Acme. Cloud.", "Analyst at Harborlight Systems. Azure, Durban."):
        wait_for(client, client.post(f"/api/jobs/{new_job(client, text)}/analyse").json()["id"])
    # Azure once per advert; React is on the CV so it isn't blamed; no degree, and "Solid" isn't SolidJS.
    assert client.get("/api/insights/gaps").json() == [
        {"name": "Azure", "jobs": 2, "must_jobs": 1}, {"name": "Docker / Kubernetes", "jobs": 1, "must_jobs": 1}]


def test_what_counts_as_a_thin_answer():
    from offerloop.questions import is_thin
    for text in ("Yes", "yes i have", "Did it", "Yes I have, that was normal practice.", "Yes, I received it after graduating."):
        assert is_thin(text), text
    for text in ("Wrote the README files", "Yes, I built the REST API for the booking app in Express"):
        assert not is_thin(text), text


def test_a_removed_answers_key_is_not_reused(make_client):
    """Reusing extra.confirmed1 would show the new answer under the old question."""
    reply = valid_reply()
    reply["ask_user"] = [{"question": "Have you used Docker?", "why": ""}, {"question": "Have you used Figma?", "why": ""}]
    client, _, _ = analysed_job(make_client, reply)

    def answer(name, text):
        question = next(q for q in client.get("/api/cv/questions").json()["open"] if name in q["question"])
        return client.post(f"/api/fact-questions/{question['id']}/answer", json={"answer": "yes", "fact_text": text}).json()["new_fact_key"]

    first = answer("Docker", "Used Docker for local development")
    facts = [f for f in client.get("/api/cv/facts").json()["version"]["facts"] if f["key"] != first]
    client.put("/api/cv/facts", json={"facts": facts, "note": "removed"})
    second = answer("Figma", "Planned the Recipe Box screens in Figma")
    assert second != first
    assert client.get("/api/cv/questions").json()["answered"] == {second: {"question": "Have you used Figma?", "thin": False}}
