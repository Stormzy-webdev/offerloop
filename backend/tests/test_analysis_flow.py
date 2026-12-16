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
    return client.post("/api/jobs", json={"raw_text": text}).json()["id"]


def test_job_text_is_saved_before_any_analysis(make_client):
    client = make_client(FakeEngine([]))
    job_id = new_job(client, "Some advert")
    body = client.get(f"/api/jobs/{job_id}").json()
    assert body["job"]["raw_text"] == "Some advert"
    assert body["analysis"] is None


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
