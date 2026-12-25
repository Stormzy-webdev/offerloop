"""Build the data pack for the hosted demo: about 30 invented applications and what every screen shows.

    backend\\.venv\\Scripts\\python -X utf8 scripts\\build_demo_data.py

What it does, in order:
  1. Builds a throwaway Offerloop database in a temp folder, with the REAL code: the Master CV is loaded,
     jobs are saved, five hand-written analysis replies (backend/tests/fixtures/demo_pack/replies) are sent through
     the manual-reply route, so scores, fact checks and the tailored CV are computed exactly as in the app.
     The CV PDFs are made with the real PDF code. No Claude call is ever made.
  2. Rewrites every timestamp from day offsets (jobs.json) relative to one fixed "today" (ANCHOR), and freezes the
     clock while the screens' data is read. Same input, same output: running it twice gives the same data.json.
  3. Reads each screen's data through the real API and writes frontend/public/demo/data.json, and copies the
     sample PDFs to frontend/public/demo/pdf/.

Dates in data.json are real dates computed from ANCHOR. "offsets" lists the same dates as day offsets, so the
demo client can shift everything to the visitor's own today (shift by whole weeks, so Monday stays Monday).
Never point this at private/. Everything comes from backend/tests/fixtures/demo_pack (an invented person).
"""

from __future__ import annotations

import argparse
import io
import json
import shutil
import sqlite3
import sys
import tempfile
from datetime import date, datetime, time, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "backend"))

from fastapi.testclient import TestClient  # noqa: E402
from pypdf import PdfReader  # noqa: E402

from offerloop.db import open_and_migrate  # noqa: E402
from offerloop.exports import AFTER_APPLYING  # noqa: E402
from offerloop.main import create_app  # noqa: E402
from offerloop.paths import DataPaths  # noqa: E402
from offerloop.seed_facts import load_file  # noqa: E402
from offerloop.startup import StartupShortcut  # noqa: E402

PACK = ROOT / "backend" / "tests" / "fixtures" / "demo_pack"
OUT_JSON = ROOT / "frontend" / "public" / "demo" / "data.json"
OUT_PDFS = ROOT / "frontend" / "public" / "demo" / "pdf"

# The demo's fixed "today" (a Thursday). Every date in the pack is an offset in days from this one.
ANCHOR = date(2026, 12, 24)
SOUTH_AFRICA = timezone(timedelta(hours=2))
CLAUDE_SECONDS = 30          # how long each pretend analysis "took" (it is excluded from your own time)
VERSION_TIMES = {1: (-50, "09:00")}   # Master CV version 1; the others are timed after the job that led to them


# ---- Time: one fixed today ----------------------------------------------------------------------------------------

def at(offset: int, hhmm: str = "12:00", seconds: int = 0) -> datetime:
    """A UTC moment: `offset` days from ANCHOR, at hh:mm UTC (all demo times are between 08:00 and 17:30)."""
    hour, minute = (int(part) for part in hhmm.split(":"))
    return datetime.combine(ANCHOR + timedelta(days=offset), time(hour, minute), tzinfo=timezone.utc) + timedelta(seconds=seconds)


def iso(moment: datetime) -> str:
    return moment.isoformat(timespec="seconds")   # "2026-12-24T09:00:00+00:00", like the app's own stamps


def day(offset: int) -> str:
    return (ANCHOR + timedelta(days=offset)).isoformat()


def freeze_clock() -> None:
    """Make the app's "now" the demo's today, wherever a module imported local_now by name."""
    import offerloop.backup, offerloop.exports, offerloop.jobview, offerloop.tracking, offerloop.usage  # noqa: F401,E401

    frozen = datetime.combine(ANCHOR, time(12, 0), tzinfo=SOUTH_AFRICA)
    for name, module in list(sys.modules.items()):
        if name.startswith("offerloop") and hasattr(module, "local_now"):
            module.local_now = lambda: frozen


# ---- The adverts: one template, so the header is always consistent with the job's fields ------------------------

def advert_text(job: dict) -> str:
    ago = job["posted_ago"]
    posted = "Posted today" if ago == 0 else f"Posted {ago} day{'s' if ago != 1 else ''} ago"
    if job["applicants"]:
        posted += f" · {job['applicants']} applicants"
    lines = [job["title"], f"{job['company']} · {job['location']} ({job['work'].capitalize()})", posted, "", "About us", job["about"], ""]
    for heading, items in (("What you'll do", job["duties"]), ("What you'll need", job["needs"]), ("Nice to have", job["nice"])):
        if items:
            lines += [heading, *[f"- {item}" for item in items], ""]
    if job["salary"]:
        lines.append(f"Salary: {job['salary']}")
    lines += job["extra"]
    if job["contact"]:
        lines.append(f"Contact: {job['contact'][0]}, {job['contact'][1]}")
    return "\n".join(lines).strip() + "\n"


# ---- Step 1: the real flows --------------------------------------------------------------------------------------

def check_ok(response):
    if response.status_code >= 400:
        raise SystemExit(f"{response.request.method} {response.request.url.path}: {response.status_code} {response.text[:300]}")
    return response.json()


def run_flows(client: TestClient, jobs: list[dict], extras: dict) -> dict[str, int]:
    """Save every job; analyse the five that have a reply; make PDFs; mark applied; move statuses. Returns key -> job id."""
    ids: dict[str, int] = {}
    for job in jobs:
        job_id = check_ok(client.post("/api/jobs", json={"raw_text": advert_text(job)}))["job"]["id"]
        ids[job["key"]] = job_id
        for name, role, link, note in job["people"]:
            check_ok(client.post(f"/api/jobs/{job_id}/people", json={"name": name, "role": role, "link": link, "note": note}))
        if job["analysed"]:
            analyse_and_apply(client, job, job_id)
            answer_questions(client, job, job_id, extras)
    # "Not now" on the Master CV changed banner for CVs that were sent long ago. (Harbourline keeps its banner.)
    for key in extras["dismiss_cv_change"]:
        check_ok(client.post(f"/api/jobs/{ids[key]}/cv-change/dismiss"))
    return ids


def analyse_and_apply(client: TestClient, job: dict, job_id: int) -> None:
    reply = json.loads((PACK / "replies" / f"{job['key']}.json").read_text(encoding="utf-8"))
    check_ok(client.post(f"/api/jobs/{job_id}/manual-reply", json={"text": json.dumps(reply)}))
    if job["key"] != "foxglove":
        # You have read it and said yes. (Foxglove is the one waiting for your review, with a blocked line to fix.)
        tailored = check_ok(client.get(f"/api/jobs/{job_id}"))["tailored"]
        check_ok(client.post(f"/api/tailored/{tailored['id']}/accept-all"))
        check_ok(client.patch(f"/api/tailored/{tailored['id']}/headline", json={"action": "accept"}))
    check_ok(client.post(f"/api/jobs/{job_id}/pdf?pages=1"))   # a junior CV on one page
    if job["status"] in AFTER_APPLYING:
        check_ok(client.post(f"/api/jobs/{job_id}/applied"))
        for _, status in job["history"]:
            check_ok(client.put(f"/api/jobs/{job_id}/status", json={"status": status}))


def answer_questions(client: TestClient, job: dict, job_id: int, extras: dict) -> None:
    """Answer "yes" to the questions the pack says were answered after this job: each makes a new Master CV version."""
    for item in extras["question_answers"]:
        if item["after_job"] != job["key"]:
            continue
        questions = check_ok(client.get(f"/api/jobs/{job_id}"))["questions"]
        match = next(q for q in questions if item["question_contains"] in q["question"])
        check_ok(client.post(f"/api/fact-questions/{match['id']}/answer",
                             json={"answer": "yes", "fact_text": item["text"], "place": item["place"]}))


def fill_answer_bank(client: TestClient, extras: dict) -> None:
    for answer in check_ok(client.get("/api/answers")):
        text = extras["answer_bank"].get(answer["question"])
        if text:
            check_ok(client.put(f"/api/answers/{answer['id']}", json={"text": text}))
    for item in extras["extra_answers"]:
        new = check_ok(client.post("/api/answers", json={"question": item["question"]}))
        check_ok(client.put(f"/api/answers/{new['id']}", json={"text": item["answer"]}))


# ---- Step 2: fixed timestamps ----------------------------------------------------------------------------------

def settle(paths: DataPaths, jobs: list[dict], ids: dict[str, int], extras: dict) -> dict[str, dict]:
    """Rewrite every date and time from the pack's day offsets. Returns each job's offsets, for data.json."""
    conn = sqlite3.connect(paths.db)
    conn.row_factory = sqlite3.Row
    offsets: dict[str, dict] = {}
    version_time: dict[int, datetime] = {1: at(*VERSION_TIMES[1])}
    asked: set[str] = set()
    conn.execute("DELETE FROM claude_calls")

    for job in jobs:
        job_id = ids[job["key"]]
        start = at(job["created"], job["at"])
        applied_stat = job["status"] in AFTER_APPLYING
        # Paste to Mark applied is `attention` seconds of your own time, plus the pretend Claude run (which doesn't count).
        applied = start + timedelta(seconds=(job["attention"] or 0) + (CLAUDE_SECONDS if job["analysed"] else 0)) if applied_stat else None
        applied_offset = job["created"] if applied_stat else None   # the same day it was saved
        # "due": the app's own default, a week after applying. A number is an explicit offset; None means no reminder.
        follow_up_off = job["created"] + 7 if job["follow_up"] == "due" else job["follow_up"]
        follow_up_on = day(follow_up_off) if (job["status"] == "applied" and follow_up_off is not None) else None
        closing = day(job["closing"]) if job["closing"] is not None else None
        posted_off = job["created"] - job["posted_ago"]

        conn.execute(
            """UPDATE jobs SET created_at=?, company=?, title=?, location=?, work_type=?, salary=?, date_posted=?,
               date_posted_basis=?, closing_date=?, contact_person=?, source=?, status=?, applied_at=?, follow_up_on=?,
               user_edits_json='{}', notes=? WHERE id=?""",
            (iso(start), job["company"], job["title"], job["location"], job["work"], job["salary"] or None, day(posted_off),
             f"{job['posted_ago']} day{'s' if job['posted_ago'] != 1 else ''} ago", closing,
             ", ".join(job["contact"]) if job["contact"] else None, job["source"], job["status"],
             iso(applied) if applied else None, follow_up_on, job["notes"], job_id))

        # ---- the event log ----
        steps: list[tuple[str, datetime, dict]] = []
        status_times = [(at(job["created"] + days, "11:00", seconds=job_id * 60), status) for days, status in job["history"]]
        if job["analysed"]:
            # Keep the app's own events, give them demo times, and clean the one that names a folder on this PC.
            previous = "applied"
            status_iter = iter(status_times)
            for row in conn.execute("SELECT * FROM events WHERE job_id = ? ORDER BY id", (job_id,)).fetchall():
                data = json.loads(row["data_json"])
                kind = row["type"]
                when = {"saved": start, "analysed": start + timedelta(seconds=41 + CLAUDE_SECONDS),
                        "pdf_made": start + timedelta(seconds=131), "applied": applied}.get(kind)
                if kind == "status":
                    when, to = next(status_iter)
                    assert data == {"from": previous, "to": to}, (job["key"], data, to)
                    previous = to
                if kind == "cv_change_dismissed":
                    when = at(-1, "15:00")
                if kind == "applied":
                    data["sent_file"] = f"{day(job['created'])}_job{job_id}_{data['sent_file'].split('_job' + str(job_id) + '_')[1]}"
                    data["follow_up_on"] = day(job["created"] + 7)
                conn.execute("UPDATE events SET at=?, data_json=?, undone_at=NULL WHERE id=?", (iso(when), json.dumps(data), row["id"]))
        else:
            conn.execute("DELETE FROM events WHERE job_id = ?", (job_id,))
            steps.append(("saved", start, {}))
            if applied_stat:
                steps.append(("applied", applied, {"previous_status": "saved", "follow_up_on": day(job["created"] + 7)}))
                previous = "applied"
                for when, status in status_times:
                    steps.append(("status", when, {"from": previous, "to": status}))
                    previous = status
                if job["followed_up"]:
                    steps.append(("followed_up", at(job["created"] + 8, "10:00", seconds=job_id), {"was_due": day(job["created"] + 7)}))
            elif job["status"] in ("skipped", "expired"):
                steps.append(("status", at(job["created"] + 1, "09:00", seconds=job_id), {"from": "saved", "to": job["status"]}))
            for kind, when, data in steps:
                conn.execute("INSERT INTO events (job_id, type, at, data_json) VALUES (?, ?, ?, ?)", (job_id, kind, iso(when), json.dumps(data)))

        # "Message sent" notes for the weekly message goal, and the people they went to.
        person_ids = [r["id"] for r in conn.execute("SELECT id FROM people WHERE job_id = ? ORDER BY id", (job_id,))]
        for offset, person in job["messages"]:
            who = person_ids[person] if person is not None else None
            conn.execute("INSERT INTO events (job_id, type, at, data_json) VALUES (?, 'message_sent', ?, ?)",
                         (job_id, iso(at(offset, "10:30", seconds=job_id)), json.dumps({"person_id": who})))
        conn.execute("UPDATE people SET created_at = ? WHERE job_id = ?", (iso(at(min(job["created"] + 1, 0), "09:00")), job_id))

        # ---- the analysis, its PDF and its Claude call ----
        if job["analysed"]:
            conn.execute("UPDATE analyses SET queued_at=?, started_at=?, finished_at=?, engine='demo', model='sonnet' WHERE job_id=?",
                         (iso(start + timedelta(seconds=40)), iso(start + timedelta(seconds=41)),
                          iso(start + timedelta(seconds=41 + CLAUDE_SECONDS)), job_id))
            conn.execute("UPDATE tailored_cvs SET updated_at=? WHERE job_id=?", (iso(start + timedelta(seconds=120)), job_id))
            conn.execute("UPDATE cv_snapshots SET created_at=? WHERE job_id=?", (iso(start + timedelta(seconds=131)), job_id))
            conn.execute("INSERT INTO claude_calls (at, local_date, analysis_id, attempt, outcome) "
                         "SELECT ?, ?, id, 1, 'ok' FROM analyses WHERE job_id = ?",
                         (iso(start + timedelta(seconds=40)), day(job["created"]), job_id))
            reply = json.loads((PACK / "replies" / f"{job['key']}.json").read_text(encoding="utf-8"))
            for question in reply["ask_user"]:
                if question["question"] not in asked:
                    asked.add(question["question"])
                    conn.execute("UPDATE fact_questions SET asked_at=? WHERE question=?",
                                 (iso(start + timedelta(seconds=41 + CLAUDE_SECONDS)), question["question"]))
            for item in extras["question_answers"]:
                if item["after_job"] == job["key"]:
                    version_id = max(version_time) + 1
                    version_time[version_id] = (applied or start) + timedelta(minutes=10 + 2 * version_id)
                    conn.execute("UPDATE fact_questions SET answered_at=? WHERE answer='yes' AND question LIKE ?",
                                 (iso(version_time[version_id]), f"%{item['question_contains']}%"))

        # Events were added in the order things were done here; put each job's log in the order things happened.
        rows = conn.execute("SELECT type, at, data_json FROM events WHERE job_id = ? ORDER BY at, id", (job_id,)).fetchall()
        conn.execute("DELETE FROM events WHERE job_id = ?", (job_id,))
        conn.executemany("INSERT INTO events (job_id, type, at, data_json) VALUES (?, ?, ?, ?)",
                         [(job_id, r["type"], r["at"], r["data_json"]) for r in rows])

        offsets[str(job_id)] = {"created": job["created"], "date_posted": posted_off, "applied": applied_offset,
                                "follow_up_on": follow_up_off if follow_up_on else None, "closing_date": job["closing"]}

    for version_id, when in version_time.items():
        conn.execute("UPDATE fact_versions SET created_at=? WHERE id=?", (iso(when), version_id))
    # Two Claude calls "today", so the usage counter has something to show.
    for n in range(extras["claude_calls_today"]):
        conn.execute("INSERT INTO claude_calls (at, local_date, analysis_id, attempt, outcome) VALUES (?, ?, NULL, 1, 'ok')",
                     (iso(at(0, "08:10", seconds=1500 * n)), day(0)))
    # The answer bank was filled in over the last month.
    for n, row in enumerate(conn.execute("SELECT id FROM answers WHERE answer != '' ORDER BY id").fetchall()):
        conn.execute("UPDATE answers SET updated_at=? WHERE id=?", (iso(at(-30 + 4 * n, "10:00")), row["id"]))
    conn.commit()
    conn.close()
    return offsets


# ---- Step 3: read every screen's data through the real API ------------------------------------------------------

def get(client: TestClient, path: str):
    response = client.get(path)
    response.raise_for_status()
    return response.json()


def backups_example() -> tuple[dict, list[dict]]:
    """The Settings screen lists backup files; the demo shows seven invented daily ones (no real folder is read)."""
    rows = [{"name": f"offerloop-{day(-n)}.db", "made_at": f"{day(-n)}T08:05", "size_kb": 640 - 6 * n, "jobs": 30 if n < 3 else 28 - n}
            for n in range(7)]
    info = {"latest": rows[0]["name"], "latest_at": rows[0]["made_at"], "count": len(rows), "folder": "backups"}
    return info, rows


def dump(client: TestClient, ids: dict[str, int], offsets: dict[str, dict], pdf_names: dict[str, str]) -> dict:
    jobs = get(client, "/api/jobs")
    versions = get(client, "/api/cv/versions")
    backup_info, backup_rows = backups_example()
    return {
        "meta": {"anchor": ANCHOR.isoformat(), "note": "Invented demo data. Dates are real dates for `anchor`; shift them by whole weeks."},
        "offsets": offsets,
        "settings": get(client, "/api/settings"),
        "usage": get(client, "/api/usage"),
        "claude_status": {"ok": True, "message": "Claude Code is connected to your Claude subscription. No API billing."},
        "contact": get(client, "/api/cv/contact"),
        "facts": get(client, "/api/cv/facts"),
        "versions": versions,
        "version_changes": {str(v["id"]): get(client, f"/api/cv/versions/{v['id']}/changes") for v in versions},
        "answers": get(client, "/api/answers"),
        "summary": get(client, "/api/summary"),
        "stats": get(client, "/api/insights/stats"),
        "gaps": get(client, "/api/insights/gaps"),
        "question_board": get(client, "/api/cv/questions"),
        "queue": [],
        "backups": backup_info,
        "backup_list": backup_rows,
        "jobs": jobs,
        "job_views": {str(item["job"]["id"]): get(client, f"/api/jobs/{item['job']['id']}") for item in jobs},
        "events": {str(item["job"]["id"]): get(client, f"/api/jobs/{item['job']['id']}/events") for item in jobs},
        "people": {str(item["job"]["id"]): get(client, f"/api/jobs/{item['job']['id']}/people") for item in jobs},
        "pdfs": {str(ids[key]): f"pdf/{name}" for key, name in pdf_names.items()},
    }


def pdf_text(source: bytes | Path) -> str:
    reader = PdfReader(io.BytesIO(source) if isinstance(source, bytes) else str(source))
    return "\n".join(page.extract_text() for page in reader.pages)


def copy_pdfs(paths: DataPaths, views: dict[str, dict], jobs: list[dict], ids: dict[str, int], target: Path) -> dict[str, str]:
    """Copy each analysed job's newest PDF next to the data. A file whose text is unchanged is left alone, so the
    PDF bytes (Chromium stamps a creation time) don't change on every run."""
    target.mkdir(parents=True, exist_ok=True)
    names: dict[str, str] = {}
    for job in jobs:
        export = views[str(ids[job["key"]])]["export"]
        if not export:
            continue
        source = paths.exports / export["file"]
        goal = target / export["file"]
        if not goal.exists() or pdf_text(goal) != pdf_text(source):
            shutil.copy2(source, goal)
        names[job["key"]] = export["file"]
    for old in target.glob("*.pdf"):
        if old.name not in names.values():
            old.unlink()
    return names


# ---- The whole thing ------------------------------------------------------------------------------------------------

def build(work: Path, out_json: Path, out_pdfs: Path) -> dict:
    jobs = sorted(json.loads((PACK / "jobs.json").read_text(encoding="utf-8"))["jobs"], key=lambda j: (j["created"], j["at"]))
    extras = json.loads((PACK / "extras.json").read_text(encoding="utf-8"))
    freeze_clock()

    paths = DataPaths(work / "data")
    paths.ensure()
    conn = open_and_migrate(paths.db)
    load_file(conn, PACK / "cv.json", note="First version of the Master CV")
    conn.close()

    def app() -> TestClient:
        # Addressed as 127.0.0.1 like the real app: the local-only guard refuses other host names.
        return TestClient(create_app(paths, startup=StartupShortcut(work / "startup")), base_url="http://127.0.0.1")

    with app() as client:
        check_ok(client.put("/api/settings", json={**get(client, "/api/settings"), **extras["settings"]}))
        ids = run_flows(client, jobs, extras)
        fill_answer_bank(client, extras)
    offsets = settle(paths, jobs, ids, extras)

    with app() as client:   # a fresh app, reading the settled database
        views = {str(i): get(client, f"/api/jobs/{i}") for i in ids.values()}
        pdf_names = copy_pdfs(paths, views, jobs, ids, out_pdfs)
        data = dump(client, ids, offsets, pdf_names)
    text = json.dumps(data, indent=1, ensure_ascii=False) + "\n"
    if str(work) in text or "AppData" in text:
        raise SystemExit("A folder on this PC leaked into the data. Fix before using it.")
    out_json.parent.mkdir(parents=True, exist_ok=True)
    out_json.write_text(text, encoding="utf-8", newline="\n")
    return data


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", type=Path, default=OUT_JSON, help="where to write data.json")
    parser.add_argument("--pdfs", type=Path, default=OUT_PDFS, help="where to copy the sample PDFs")
    parser.add_argument("--work", type=Path, help="an empty folder for the throwaway database (default: a new temp folder)")
    args = parser.parse_args()
    for target in (args.out.resolve(), args.pdfs.resolve(), (args.work or Path(tempfile.gettempdir())).resolve()):
        if (ROOT / "private") in [target, *target.parents]:
            sys.exit("Refusing to touch private/.")
    work = args.work or Path(tempfile.mkdtemp(prefix="offerloop-demo-build-"))
    if work.exists() and any(work.iterdir()):
        sys.exit(f"{work} isn't empty.")
    try:
        data = build(work, args.out, args.pdfs)
    finally:
        if args.work is None:
            shutil.rmtree(work, ignore_errors=True)
    statuses = sorted({item["job"]["status"] for item in data["jobs"]})
    print(f"Wrote {args.out}: {len(data['jobs'])} jobs, statuses: {', '.join(statuses)}; {len(data['pdfs'])} sample PDFs in {args.pdfs}.")


if __name__ == "__main__":
    main()
