"""Fill an empty data folder with the fictional demo person and one analysed job.

    backend\\.venv\\Scripts\\python scripts\\load_demo.py <empty folder>

Used for screenshots: everything comes from backend/tests/fixtures (an invented
person and advert), and the analysis is a hand-written reply sent through the
manual route, so no Claude call is made. Never point this at private/.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "backend"))

from fastapi.testclient import TestClient  # noqa: E402

from offerloop.db import open_and_migrate  # noqa: E402
from offerloop.main import create_app  # noqa: E402
from offerloop.paths import DataPaths  # noqa: E402
from offerloop.seed_facts import load_file  # noqa: E402

FIXTURES = ROOT / "backend" / "tests" / "fixtures"


def demo_reply() -> dict:
    reply = json.loads((FIXTURES / "demo_reply.json").read_text(encoding="utf-8"))
    reply.pop("_comment", None)
    return reply


def load(folder: Path) -> int:
    """Seed facts, save the advert, apply the reply. Returns the job id."""
    paths = DataPaths(folder)
    paths.ensure()
    conn = open_and_migrate(paths.db)
    load_file(conn, FIXTURES / "fictional_cv.json", note="Demo person")
    conn.close()

    # Addressed as 127.0.0.1, like the real app: the local-only guard (guard.py) refuses other host names.
    with TestClient(create_app(paths=paths), base_url="http://127.0.0.1") as client:
        advert = (FIXTURES / "demo_advert.txt").read_text(encoding="utf-8")
        job_id = client.post("/api/jobs", json={"raw_text": advert}).json()["job"]["id"]
        response = client.post(f"/api/jobs/{job_id}/manual-reply", json={"text": json.dumps(demo_reply())})
        response.raise_for_status()
    return job_id


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    target = Path(sys.argv[1]).resolve()
    if (ROOT / "private") in [target, *target.parents]:
        sys.exit("Refusing to write demo data into private/.")
    if target.exists() and any(target.iterdir()):
        sys.exit(f"{target} isn't empty.")
    print(f"Demo job id: {load(target)}")
