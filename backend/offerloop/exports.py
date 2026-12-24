"""Making the CV PDF for a job, and marking the job as applied.

Export: build the page from the latest tailored CV, print it, check it, save
it as <Name>_CV_<Role>.pdf in private/exports, and keep a snapshot row with
the exact HTML. Making the PDF again overwrites the file and adds a new snapshot.

Applied: copy the latest export to private/exports/sent/, so the CV you
sent is kept even if you make a new PDF later, then set the follow-up date.
Undo puts the job back exactly as it was.
"""

from __future__ import annotations

import io
import json
import re
import shutil
import sqlite3
from datetime import datetime, timedelta, timezone
from pathlib import Path

from pydantic import BaseModel
from pypdf import PdfReader

from .analyses import get_analysis
from .cv.contact import get_contact
from .cv.facts import FactSet, get_version
from .events import record_event
from .jobs import Job, get_job
from .paths import DataPaths
from .domain.title_clean import clean_title
from .domain.advert_match import advert_matcher
from .domain.factcheck import build_vocabulary
from .pdf.document import from_tailored
from .pdf.readability import Readability, check, last_page_fill
from .config import personal_rules, tailoring_rules
from .pdf.render import TrimRules, render
from .tailoring import final_headline, latest_tailored_cv
from .usage import local_now

FOLLOW_UP_DAYS = 7
# The statuses a job can have once it's applied for (tracking.py uses the same list).
# "withdrawn" = you applied, then pulled out. (expired is different: the advert closed before you applied.)
AFTER_APPLYING = ("applied", "replied", "interview", "offer", "rejected", "no_reply", "withdrawn")


class ExportError(Exception):
    """Why a PDF can't be made or a job can't be marked applied; shown to the user."""


class Export(BaseModel):
    snapshot_id: int
    file: str                 # file name inside the exports folder
    pages: int
    cut: list[str]            # lines left out to fit two pages
    cut_line_ids: list[str | None] = []   # the CV line each cut text came from (filled in when a job is shown), for "Keep this"
    readability: Readability
    created_at: str
    last_page_fill: float = 1.0   # how far down the last page the text reaches (0 empty, 1 full)


def _fill_of(pdf: bytes | Path) -> float:
    """last_page_fill of a PDF given as bytes or a path; 1.0 (no warning) if it can't be read."""
    try:
        reader = PdfReader(io.BytesIO(pdf) if isinstance(pdf, bytes) else str(pdf))
        return last_page_fill(reader)
    except Exception:
        return 1.0


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _safe(text: str) -> str:
    """Letters, digits and underscores only, so the name works everywhere: "Junior Dev (React)" -> "Junior_Dev_React"."""
    return re.sub(r"[^A-Za-z0-9]+", "_", text).strip("_")


def file_name(person: str, role: str | None) -> str:
    name = _safe(person) or "CV"
    role_part = _safe(clean_title(role or ""))[:50].strip("_")
    return f"{name}_CV_{role_part}.pdf" if role_part else f"{name}_CV.pdf"


def export_pdf(conn: sqlite3.Connection, job_id: int, paths: DataPaths, max_pages: int = 2) -> Export:
    """Make the PDF. max_pages=1 cuts the least relevant bullets until the CV fits one page."""
    job = get_job(conn, job_id)
    if job is None:
        raise ExportError("Job not found.")
    row = conn.execute("SELECT id, analysis_id FROM tailored_cvs WHERE job_id = ? ORDER BY id DESC LIMIT 1",
                       (job_id,)).fetchone()
    if row is None:
        raise ExportError("Analyse this job first: the PDF is made from its tailored CV.")
    cv = latest_tailored_cv(conn, row["analysis_id"])
    analysis = get_analysis(conn, row["analysis_id"])
    assert cv is not None and analysis is not None and analysis.reply is not None
    version = get_version(conn, cv.fact_version_id)
    contact = get_contact(conn)
    if not contact.name:
        raise ExportError("Add your name and contact details on the Master CV screen first.")

    # The headline under your name: the tailored one if you accepted it, else your own.
    contact = contact.model_copy(update={"headline": final_headline(cv, contact.headline)})
    doc = from_tailored(cv, FactSet(facts=version.facts if version else []), contact)
    mine = personal_rules(paths.root)
    facts = FactSet(facts=version.facts if version else [])
    # Bullets that share a skill or topic with the advert's requirements and duties are cut last.
    asks = [r.text for r in analysis.reply.requirements if r.category != "location_eligibility"]
    trim = TrimRules(never_trim=tuple(mine.never_trim), trim_first=tuple(mine.trim_first),
                     build_starts=tuple(tailoring_rules().built["verb_starts"]),
                     matches=advert_matcher(asks, build_vocabulary(facts.approved())))
    rendered = render(doc, analysis.reply.relevance_order, max_pages=max_pages, rules=trim)
    readability = check(rendered.pdf, doc, max_pages=max_pages)
    # Pinned bullets are never cut, so too many of them can leave the CV over the limit: say so.
    if rendered.pages > max_pages and any(b.pinned for e in doc.experience + doc.projects for b in e.bullets):
        readability = Readability(ok=False, problems=[
            *readability.problems,
            f"The bullets you kept make this CV {rendered.pages} pages. Unpin one to get it to {max_pages}."])

    paths.exports.mkdir(parents=True, exist_ok=True)
    name = file_name(contact.name, job.title)
    target = paths.exports / name
    try:
        target.write_bytes(rendered.pdf)
    except PermissionError:
        raise ExportError(f"{name} is open in another program. Close it and try again.")

    created = _now()
    cursor = conn.execute(
        "INSERT INTO cv_snapshots (job_id, tailored_cv_id, html, pdf_path, cut_items_json, created_at) VALUES (?, ?, ?, ?, ?, ?)",
        (job_id, cv.id, rendered.html, str(target), json.dumps(rendered.cut), created),
    )
    conn.commit()
    snapshot_id = int(cursor.lastrowid or 0)
    archive_older_pdfs(conn, job_id, snapshot_id, paths)
    record_event(conn, job_id, "pdf_made", {"snapshot_id": snapshot_id, "file": name, "pages": rendered.pages,
                                            "cut": len(rendered.cut), "readable": readability.ok,
                                            "problems": readability.problems})
    return Export(snapshot_id=snapshot_id, file=name, pages=rendered.pages, cut=rendered.cut,
                  readability=readability, created_at=created, last_page_fill=_fill_of(rendered.pdf))


def archive_older_pdfs(conn: sqlite3.Connection, job_id: int, keep_snapshot_id: int, paths: DataPaths) -> int:
    """Move this job's earlier PDFs into exports/old, so only the newest one sits next to the others.

    A job's title can change, and then so does the file name: two CVs for one job side by side, easy to attach
    the wrong one. The snapshots keep working because their stored path is updated. The copy in exports/sent
    (what you actually sent) is never touched.
    """
    newest = conn.execute("SELECT pdf_path FROM cv_snapshots WHERE id = ?", (keep_snapshot_id,)).fetchone()
    keep = Path(newest["pdf_path"]) if newest else None
    old_dir = paths.exports / "old"
    moved = 0
    for row in conn.execute("SELECT id, pdf_path FROM cv_snapshots WHERE job_id = ? AND id < ? AND pdf_path IS NOT NULL",
                            (job_id, keep_snapshot_id)).fetchall():
        path = Path(row["pdf_path"])
        if path == keep or path.parent != paths.exports or not path.is_file():
            continue   # same file name as the new one, already moved, or somewhere else
        old_dir.mkdir(parents=True, exist_ok=True)
        target = old_dir / path.name
        if target.exists():
            target = old_dir / f"{path.stem}_{row['id']}{path.suffix}"
        try:
            shutil.move(str(path), str(target))
        except OSError:
            continue   # open in a viewer: leave it, try again next time
        conn.execute("UPDATE cv_snapshots SET pdf_path = ? WHERE id = ?", (str(target), row["id"]))
        moved += 1
    conn.commit()
    return moved


def latest_export(conn: sqlite3.Connection, job_id: int) -> Export | None:
    """The newest PDF made for a job, if its file still exists."""
    row = conn.execute("SELECT * FROM cv_snapshots WHERE job_id = ? AND pdf_path IS NOT NULL ORDER BY id DESC LIMIT 1",
                       (job_id,)).fetchone()
    if row is None:
        return None
    path = Path(row["pdf_path"])
    event = conn.execute("SELECT data_json FROM events WHERE type = 'pdf_made' AND json_extract(data_json, '$.snapshot_id') = ?",
                         (row["id"],)).fetchone()
    data = json.loads(event["data_json"]) if event else {}
    return Export(snapshot_id=row["id"], file=path.name, pages=data.get("pages", 0),
                  cut=json.loads(row["cut_items_json"]), created_at=row["created_at"],
                  readability=Readability(ok=data.get("readable", True), problems=data.get("problems", [])),
                  last_page_fill=_fill_of(path) if path.is_file() else 1.0)


def mark_applied(conn: sqlite3.Connection, job_id: int, paths: DataPaths) -> Job:
    job = get_job(conn, job_id)
    if job is None:
        raise ExportError("Job not found.")
    if job.status in AFTER_APPLYING:
        raise ExportError("This job is already marked as applied.")
    export = latest_export(conn, job_id)
    if export is None:
        raise ExportError("Make the PDF first, so Offerloop can keep a copy of the CV you sent.")
    source = paths.exports / export.file
    if not source.is_file():
        raise ExportError("The PDF file is missing. Make the PDF again.")

    # Keep the exact CV that was sent, even if a new PDF is made later.
    today = local_now().date()
    sent_dir = paths.exports / "sent"
    sent_dir.mkdir(parents=True, exist_ok=True)
    sent = sent_dir / f"{today.isoformat()}_job{job_id}_{export.file}"
    shutil.copy2(source, sent)

    follow_up = today + timedelta(days=FOLLOW_UP_DAYS)
    conn.execute("UPDATE jobs SET status = 'applied', applied_at = ?, follow_up_on = ? WHERE id = ?",
                 (_now(), follow_up.isoformat(), job_id))
    conn.commit()
    record_event(conn, job_id, "applied", {"snapshot_id": export.snapshot_id, "sent_file": str(sent),
                                           "previous_status": job.status, "follow_up_on": follow_up.isoformat()})
    return get_job(conn, job_id)  # type: ignore[return-value]


def undo_applied(conn: sqlite3.Connection, job_id: int) -> Job:
    row = conn.execute("SELECT id, data_json FROM events WHERE job_id = ? AND type = 'applied' AND undone_at IS NULL "
                       "ORDER BY id DESC LIMIT 1", (job_id,)).fetchone()
    if row is None:
        raise ExportError("This job isn't marked as applied.")
    job = get_job(conn, job_id)
    if job is None or job.status != "applied":
        # Undo is for a mistaken click. Once there's a reply or an interview it's a real application.
        raise ExportError("Set the status back to Applied before undoing.")
    data = json.loads(row["data_json"])
    conn.execute("UPDATE jobs SET status = ?, applied_at = NULL, follow_up_on = NULL WHERE id = ?",
                 (data.get("previous_status", "saved"), job_id))
    conn.execute("UPDATE events SET undone_at = ? WHERE id = ?", (_now(), row["id"]))
    conn.commit()
    # The copy in exports/sent is removed too: nothing was sent after all.
    sent = Path(data.get("sent_file", ""))
    if sent.is_file():
        sent.unlink()
    return get_job(conn, job_id)  # type: ignore[return-value]
