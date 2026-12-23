"""Second opinion: suggestions are fact-checked, never applied, and respect the limit and the queue."""

from __future__ import annotations

from test_analysis_flow import make_client, new_job, wait_for  # noqa: F401  (make_client is a fixture)
from test_one_shot_cv import ADVERT, FACT_LIST, ScriptedEngine, fact_text, good_reply

from offerloop.ai.review import SYSTEM


def start(make_client, *review_replies: dict):
    """An analysed job whose engine answers the analysis first, then the review replies."""
    engine = ScriptedEngine(good_reply(), *review_replies)
    client = make_client(engine, with_facts=False)
    assert client.put("/api/cv/facts", json={"facts": FACT_LIST}).status_code == 200
    job_id = new_job(client, ADVERT)
    assert wait_for(client, client.post(f"/api/jobs/{job_id}/analyse").json()["id"])["status"] == "done"
    return engine, client, job_id


def line_with(view: dict, fact_id: str) -> dict:
    return next(ln for ln in view["tailored"]["lines"] if ln["fact_ids"] == [fact_id])


def test_a_valid_suggestion_comes_back_and_nothing_is_changed(make_client):
    engine, client, job_id = start(make_client, {"suggestions": [], "comments": []})
    before = client.get(f"/api/jobs/{job_id}").json()
    target = line_with(before, "job.lantern.b1")
    better = fact_text("job.lantern.b1").rstrip(".") + " every week."
    engine.replies[-1] = {"suggestions": [{"line_id": target["id"], "new_text": better, "reason": "Shows the rhythm."}],
                          "comments": ["The profile could name the advert's AI focus.", "  ", "Good project order."]}
    result = client.post(f"/api/jobs/{job_id}/review").json()
    assert [s["new_text"] for s in result["suggestions"]] == [better]
    assert result["suggestions"][0]["old_text"] == target["text"] and result["dropped"] == 0
    assert result["comments"] == ["The profile could name the advert's AI focus.", "Good project order."]
    # The CV itself is untouched.
    after = client.get(f"/api/jobs/{job_id}").json()
    assert line_with(after, "job.lantern.b1")["text"] == target["text"]
    assert client.get("/api/usage").json()["used_today"] == 2     # the analysis and the review


def test_a_suggestion_that_invents_a_number_is_dropped_and_counted(make_client):
    engine, client, job_id = start(make_client, {"suggestions": []})
    target = line_with(client.get(f"/api/jobs/{job_id}").json(), "job.lantern.b1")
    engine.replies[-1] = {"suggestions": [
        {"line_id": target["id"], "new_text": "Built a dashboard used by 900 dispatchers daily.", "reason": "More impact."},
        {"line_id": "l999", "new_text": "Anything.", "reason": "Not a real line."},
    ], "comments": []}
    result = client.post(f"/api/jobs/{job_id}/review").json()
    assert result["suggestions"] == [] and result["dropped"] == 1


def test_the_prompt_has_the_cv_facts_advert_and_no_command_characters(make_client):
    engine, client, job_id = start(make_client, {"suggestions": [], "comments": []})
    client.post(f"/api/jobs/{job_id}/review")
    prompt = engine.prompts[-1]
    assert "CV LINES" in prompt.user and "CANDIDATE FACTS" in prompt.user and "<job_posting>" in prompt.user
    assert not any(ch in SYSTEM for ch in "&<>|^%")


def test_review_respects_the_daily_limit_and_needs_a_cv(make_client):
    engine, client, job_id = start(make_client, {"suggestions": [], "comments": []})
    settings = client.get("/api/settings").json()
    client.put("/api/settings", json={**settings, "daily_limit": 1})
    response = client.post(f"/api/jobs/{job_id}/review")
    assert response.status_code == 409 and "calls" in response.json()["detail"]
    fresh = new_job(client, "Developer at Invented Co. Nothing analysed yet.")
    assert client.post(f"/api/jobs/{fresh}/review").status_code == 409


def test_an_invalid_reply_is_an_error_not_a_crash(make_client):
    engine, client, job_id = start(make_client, {"suggestions": "not a list"})
    response = client.post(f"/api/jobs/{job_id}/review")
    assert response.status_code == 409 and "expected shape" in response.json()["detail"]
