"""CV PDF, export and "applied" tests, using the fictional demo person and advert.

These print real PDFs with installed Edge, so they're skipped on a machine without it.
"""

import io
import shutil
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from pypdf import PdfReader

from offerloop.exports import file_name
from offerloop.main import create_app
from offerloop.paths import DataPaths
from test_demo_fixture import _load_demo_module

EDGE = Path(r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe")
pytestmark = pytest.mark.skipif(not EDGE.exists() and not shutil.which("msedge"), reason="needs Microsoft Edge")


@pytest.fixture
def demo(tmp_path):
    job_id = _load_demo_module().load(tmp_path)
    with TestClient(create_app(paths=DataPaths(tmp_path))) as client:
        yield client, job_id, tmp_path


def test_file_name_is_safe():
    assert file_name("Thandi Mokoena", "Junior Full Stack Developer (React/Node)") == \
        "Thandi_Mokoena_CV_Junior_Full_Stack_Developer_React_Node.pdf"
    assert file_name("Thandi Mokoena", None) == "Thandi_Mokoena_CV.pdf"


def test_pdf_is_made_readable_and_uses_reviewed_wording(demo):
    client, job_id, folder = demo
    tailored = client.get(f"/api/jobs/{job_id}").json()["tailored"]
    # Accept the REST API rewording (l4); leave the blocked "5 interns" line (l5) unreviewed.
    client.patch(f"/api/tailored/{tailored['id']}/lines/l4", json={"action": "accept"})

    export = client.post(f"/api/jobs/{job_id}/pdf").json()
    assert export["file"] == "Thandi_Mokoena_CV_Junior_Full_Stack_Developer.pdf"
    assert export["pages"] <= 2 and export["readability"]["ok"], export["readability"]

    pdf = (folder / "exports" / export["file"]).read_bytes()
    text = " ".join((page.extract_text() or "") for page in PdfReader(io.BytesIO(pdf)).pages)
    flat = " ".join(text.split())
    assert "Built a REST API in FastAPI" in flat          # accepted suggestion
    assert "Led a team of 3 interns" in flat              # blocked suggestion: original wording
    assert "5 interns" not in flat and "TypeScript" not in flat
    assert "PROFESSIONAL EXPERIENCE" in flat and "Lantern Logistics" in flat

    # The view remembers the export, and the file can be opened.
    assert client.get(f"/api/jobs/{job_id}").json()["export"]["file"] == export["file"]
    assert client.get(f"/api/exports/{export['file']}").headers["content-type"] == "application/pdf"
    assert client.get("/api/exports/..%2Foffer loop.db").status_code == 404


def test_mark_applied_and_undo(demo):
    client, job_id, folder = demo
    assert client.post(f"/api/jobs/{job_id}/applied").status_code == 409  # no PDF yet
    client.post(f"/api/jobs/{job_id}/pdf")

    job = client.post(f"/api/jobs/{job_id}/applied").json()
    assert job["status"] == "applied" and job["applied_at"] and job["follow_up_on"]
    sent = list((folder / "exports" / "sent").glob("*.pdf"))
    assert len(sent) == 1
    assert client.post(f"/api/jobs/{job_id}/applied").status_code == 409  # not twice

    job = client.delete(f"/api/jobs/{job_id}/applied").json()
    assert job["status"] == "saved" and job["applied_at"] is None and job["follow_up_on"] is None
    assert not list((folder / "exports" / "sent").glob("*.pdf"))
    events = [e for e in client.get(f"/api/jobs/{job_id}/events").json() if e["type"] == "applied"]
    assert events[0]["undone_at"]


def test_last_page_fill_measures_how_far_down_the_text_reaches():
    """The "no empty half page" check: a line at the top is nearly empty, a full page is nearly full."""
    from offerloop.pdf.readability import last_page_fill
    from offerloop.pdf.render import print_pdf

    top_only = print_pdf("<html><body><p>Only one line, at the top.</p></body></html>")
    assert last_page_fill(PdfReader(io.BytesIO(top_only))) < 0.2

    lines = "".join(f"<p style='margin:0;line-height:20px'>Line {n}</p>" for n in range(36))  # about 720px of text
    full = print_pdf(f"<html><body>{lines}</body></html>")
    reader = PdfReader(io.BytesIO(full))
    assert len(reader.pages) == 1 and last_page_fill(reader) > 0.6


def test_fit_to_one_page_cuts_until_it_fits(demo):
    """"Fit to one page" (?pages=1): the demo CV is one page already, so squeezing changes nothing but must work."""
    client, job_id, _ = demo
    tailored = client.get(f"/api/jobs/{job_id}").json()["tailored"]
    client.patch(f"/api/tailored/{tailored['id']}/lines/l4", json={"action": "accept"})
    one = client.post(f"/api/jobs/{job_id}/pdf?pages=1").json()
    assert one["pages"] == 1 and 0 < one["last_page_fill"] <= 1
    assert client.get(f"/api/jobs/{job_id}").json()["export"]["last_page_fill"] == one["last_page_fill"]
    assert client.post(f"/api/jobs/{job_id}/pdf?pages=3").status_code == 422


def test_a_cv_with_only_never_trim_projects_still_ends_on_two_pages():
    """Regression: when every cuttable project was in never_trim, nothing was cut and the CV ran to 3 pages."""
    from offerloop.cv.contact import Contact
    from offerloop.pdf.document import Bullet, CVDocument, Entry
    from offerloop.pdf.render import TrimRules, render

    words = "Built a small tested service for the support team and wrote up how it works for the next person. " * 2
    projects = [Entry(key=f"proj.p{n}", heading=f"Project {n}", stack="Stack: Python, React",
                      bullets=[Bullet(text=f"{words}{b}", fact_key=f"proj.p{n}.b{b}") for b in range(4)])
                for n in range(11)]
    doc = CVDocument(contact=Contact(name="Thandi Mokoena"), profile="Developer.", projects=projects)
    rules = TrimRules(never_trim=tuple(p.key for p in projects))

    result = render(doc, [], rules=rules)

    assert result.pages <= 2
    assert result.cut                                   # something was cut, and the user is told what
    assert all(p.bullets for p in doc.projects)         # but no heading was left empty
