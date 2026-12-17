"""Deleting a job: only before applying, children first, and Claude usage is never given back."""

import pytest
from fastapi.testclient import TestClient

from offerloop.db import connect
from offerloop.main import create_app
from offerloop.paths import DataPaths
from offerloop.usage import record_call, calls_today
from test_demo_fixture import _load_demo_module


@pytest.fixture
def demo(tmp_path):
    job_id = _load_demo_module().load(tmp_path)
    with TestClient(create_app(paths=DataPaths(tmp_path))) as client:
        yield client, job_id, tmp_path


def test_delete_removes_the_job_and_everything_under_it(demo):
    client, job_id, folder = demo
    conn = connect(DataPaths(folder).db)
    analysis_id = conn.execute("SELECT id FROM analyses WHERE job_id = ?", (job_id,)).fetchone()[0]
    record_call(conn, analysis_id, 1)
    used = calls_today(conn)
    assert used >= 1

    assert client.delete(f"/api/jobs/{job_id}").status_code == 200

    assert client.get(f"/api/jobs/{job_id}").status_code == 404
    for table in ("analyses", "tailored_cvs", "events"):
        assert conn.execute(f"SELECT COUNT(*) FROM {table} WHERE job_id = ?", (job_id,)).fetchone()[0] == 0
    assert conn.execute("SELECT COUNT(*) FROM scores WHERE analysis_id = ?", (analysis_id,)).fetchone()[0] == 0
    assert calls_today(conn) == used          # today's usage count is unchanged


def test_applied_jobs_cannot_be_deleted(demo):
    client, job_id, folder = demo
    conn = connect(DataPaths(folder).db)
    conn.execute("UPDATE jobs SET status = 'applied' WHERE id = ?", (job_id,))   # Mark applied needs a PDF; skip that here
    conn.commit()
    response = client.delete(f"/api/jobs/{job_id}")
    assert response.status_code == 422
    assert client.get(f"/api/jobs/{job_id}").status_code == 200


def test_deleting_a_missing_job_is_404(demo):
    client, _, _ = demo
    assert client.delete("/api/jobs/9999").status_code == 404
