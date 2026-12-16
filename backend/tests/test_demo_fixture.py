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
