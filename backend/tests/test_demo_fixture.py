"""The screenshot demo (scripts/load_demo.py) must stay valid as the schema and checks change."""

import importlib.util
from pathlib import Path

from fastapi.testclient import TestClient

from offerloop.main import create_app
from offerloop.paths import DataPaths

SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "load_demo.py"


def _load_demo_module():
    spec = importlib.util.spec_from_file_location("load_demo", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_demo_job_shows_every_part_of_the_job_screen(tmp_path):
    job_id = _load_demo_module().load(tmp_path)
    with TestClient(create_app(paths=DataPaths(tmp_path))) as client:
        view = client.get(f"/api/jobs/{job_id}").json()

    assert view["job"]["company"] == "Harbourline Software"
    assert view["freshness"]["basis"] == "2 days ago"
    assert view["score"]["score"]["verdict"] == "Apply"
    # Exactly one line is meant to be blocked: the one that says 5 interns and TypeScript.
    blocked = [line for line in view["tailored"]["lines"] if not line["check"]["ok"]]
    assert [line["fact_ids"] for line in blocked] == [["job.lantern.b3"]]
    assert len(view["questions"]) == 2
    assert len(view["best_projects"]) == 2


def test_recruiter_note_and_headline_review(tmp_path):
    job_id = _load_demo_module().load(tmp_path)
    with TestClient(create_app(paths=DataPaths(tmp_path))) as client:
        view = client.get(f"/api/jobs/{job_id}").json()
        # The recruiter's name comes from the advert, so it isn't flagged.
        assert view["outreach"]["note"].startswith("Hi Lindiwe")
        assert view["outreach"]["check"]["ok"], view["outreach"]["check"]["problems"]

        tailored = view["tailored"]
        assert tailored["headline_state"] == "proposed"
        kept = client.patch(f"/api/tailored/{tailored['id']}/headline", json={"action": "reject"}).json()
        assert kept["headline_state"] == "rejected"
        used = client.patch(f"/api/tailored/{tailored['id']}/headline", json={"action": "accept"}).json()
        assert used["headline_state"] == "accepted"


def test_the_pdf_headline_is_the_suggestion_only_once_accepted():
    from offerloop.domain.factcheck import LineCheck
    from offerloop.tailoring import TailoredCV, final_headline

    cv = TailoredCV(id=1, job_id=1, analysis_id=1, fact_version_id=1, headline="Junior Full Stack Developer",
                    headline_check=LineCheck(ok=True, problems=[], flags=[]), lines=[], updated_at="")
    assert final_headline(cv, "Junior Web Developer") == "Junior Web Developer"
    cv.headline_state = "accepted"
    assert final_headline(cv, "Junior Web Developer") == "Junior Full Stack Developer"
    cv.headline_check = LineCheck(ok=False, problems=["x"], flags=[])
    assert final_headline(cv, "Junior Web Developer") == "Junior Web Developer"  # blocked: never used


def test_cover_note_is_shown_and_fact_checked(tmp_path):
    job_id = _load_demo_module().load(tmp_path)
    with TestClient(create_app(paths=DataPaths(tmp_path))) as client:
        note = client.get(f"/api/jobs/{job_id}").json()["cover_note"]
        assert note["note"].startswith("Hello, I'd like to apply")
        # It honestly names TypeScript as a gap, which the fact check reports; nothing else is flagged.
        assert not note["check"]["ok"]
        assert all("TypeScript" in problem for problem in note["check"]["problems"])


def test_the_demo_loader_works_without_the_test_settings(tmp_path, monkeypatch):
    """scripts/load_demo.py runs outside pytest, where "testserver" isn't an allowed host name."""
    monkeypatch.delenv("OFFERLOOP_EXTRA_HOSTS", raising=False)
    assert _load_demo_module().load(tmp_path) == 1
