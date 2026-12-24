"""The hosted demo's data pack (scripts/build_demo_data.py -> frontend/public/demo/data.json) must stay valid,
complete and free of anything real. It reads the committed file; it doesn't rebuild it (that needs Edge for the PDFs)."""

import io
import json
import re
from datetime import date, timedelta
from pathlib import Path

import pytest
from pypdf import PdfReader

from offerloop.ai.schema import AnalysisReply
from offerloop.insights import GapCount
from offerloop.jobview import JobListItem, JobView
from offerloop.tracking import Stats, Summary

ROOT = Path(__file__).resolve().parents[2]
DEMO = ROOT / "frontend" / "public" / "demo"
PACK = Path(__file__).parent / "fixtures" / "demo_pack"
ALL_STATUSES = {"saved", "applied", "replied", "interview", "offer", "rejected", "no_reply", "withdrawn", "expired", "skipped"}
EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@([A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)+)")


@pytest.fixture(scope="module")
def raw() -> str:
    return (DEMO / "data.json").read_text(encoding="utf-8")


@pytest.fixture(scope="module")
def data(raw) -> dict:
    return json.loads(raw)


def test_thirty_jobs_with_every_status(data):
    assert len(data["jobs"]) == 30
    assert {item["job"]["status"] for item in data["jobs"]} == ALL_STATUSES
    # Enough known outcomes for Stats to give real advice, not "too early to say".
    assert data["stats"]["known_outcomes"] >= 22
    assert data["stats"]["outcomes_needed"] == 0 and data["stats"]["advice"] is not None


def test_every_part_has_the_shape_the_screens_expect(data):
    """The same Pydantic models the backend sends. If a model changes, this says the pack needs rebuilding."""
    for item in data["jobs"]:
        JobListItem.model_validate(item)
    for view in data["job_views"].values():
        JobView.model_validate(view)
    Summary.model_validate(data["summary"])
    Stats.model_validate(data["stats"])
    for gap in data["gaps"]:
        GapCount.model_validate(gap)


def test_five_jobs_have_a_full_saved_analysis(data):
    analysed = [v for v in data["job_views"].values() if v["analysis"] is not None]
    assert len(analysed) == 5
    for view in analysed:
        assert view["score"] and view["tailored"]["lines"] and view["cover_note"] and view["outreach"]
        assert view["requirements"] and view["best_projects"] and view["export"]
        assert view["analysis"]["engine"] == "demo"
    # The fact check is real: at least one line is blocked, and every blocked line says why.
    blocked = [line for v in analysed for line in v["tailored"]["lines"] if not line["check"]["ok"]]
    assert blocked and all(line["check"]["problems"] for line in blocked)
    # The skill-gap list is filled in and its top row is shared by several jobs.
    assert data["gaps"] and data["gaps"][0]["jobs"] >= 3


def test_every_job_id_referenced_exists(data):
    ids = {str(item["job"]["id"]) for item in data["jobs"]}
    assert set(data["job_views"]) == ids
    assert set(data["events"]) == ids and set(data["people"]) == ids and set(data["offsets"]) == ids
    assert set(data["pdfs"]) <= ids
    summary = data["summary"]
    for entry in summary["follow_ups"] + summary["silent"]:
        assert str(entry["job_id"]) in ids
    for view in data["job_views"].values():
        assert all(str(d["job_id"]) in ids for d in view["duplicates"])
        assert str(view["job"]["id"]) in ids
    for group in data["people"].values():
        assert all(str(p["job_id"]) in ids for p in group["people"])
    # A saved PDF exists for every job that points at one.
    for path in data["pdfs"].values():
        assert (DEMO / path).is_file()
    for view in data["job_views"].values():
        if view["export"]:
            assert f"pdf/{view['export']['file']}" in data["pdfs"].values()


def test_nothing_real_in_the_data(raw, data):
    assert "private" not in raw.lower()
    # Only example addresses; and no folder of this PC.
    assert all(m.group(1).lower().endswith("example.com") for m in EMAIL.finditer(raw))
    assert not re.search(r"appdata|[A-Za-z]:\\\\|/Users/", raw, re.IGNORECASE)
    assert data["contact"]["name"] == "Thandi Mokoena" and data["contact"]["email"].endswith("@example.com")
    # The sample PDFs too: the text on them is the invented person's.
    for path in DEMO.glob("pdf/*.pdf"):
        text = "\n".join(page.extract_text() for page in PdfReader(io.BytesIO(path.read_bytes())).pages)
        assert "Thandi Mokoena" in text
        assert all(m.group(1).lower().endswith("example.com") for m in EMAIL.finditer(text))


def test_the_pack_fixtures_are_consistent_and_invented():
    jobs = json.loads((PACK / "jobs.json").read_text(encoding="utf-8"))["jobs"]
    assert len({j["company"] for j in jobs}) == len(jobs) == 30     # thirty different made-up companies
    analysed = {j["key"] for j in jobs if j["analysed"]}
    assert analysed == {p.stem for p in (PACK / "replies").glob("*.json")}
    for path in (PACK / "replies").glob("*.json"):
        AnalysisReply.model_validate(json.loads(path.read_text(encoding="utf-8")))
    text = "".join(p.read_text(encoding="utf-8") for p in PACK.rglob("*.json"))
    assert all(m.group(1).lower().endswith("example.com") for m in EMAIL.finditer(text))


def test_dates_follow_the_day_offsets(data):
    """Dates are stored as real dates for the anchor day, and as day offsets so the demo can shift them."""
    anchor = date.fromisoformat(data["meta"]["anchor"])
    for item in data["jobs"]:
        job, offsets = item["job"], data["offsets"][str(item["job"]["id"])]
        assert job["created_at"][:10] == (anchor + timedelta(days=offsets["created"])).isoformat()
        assert job["date_posted"] == (anchor + timedelta(days=offsets["date_posted"])).isoformat()
        for field in ("closing_date", "follow_up_on"):
            if offsets[field] is None:
                assert job[field] is None
            else:
                assert job[field] == (anchor + timedelta(days=offsets[field])).isoformat()
        # Nothing is dated after "today", except reminders and closing dates.
        assert job["created_at"][:10] <= anchor.isoformat()
