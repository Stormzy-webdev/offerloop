"""Adds made-up jobs in different states to a demo data folder (fictional data only).

Run after load_demo.py:   python scripts\add_demo_jobs.py <the same demo folder>
It adds job ids 2 to 7: applied (follow-up due), applied, interview, rejected, saved (closes soon), skipped.
"""
import sqlite3
import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

db = Path(sys.argv[1]) / "offerloop.db"
today = date.today()
now = datetime.now(timezone.utc)
jobs = [
    # title, company, status, applied days ago, follow up offset (days from today), closing offset
    ("Graduate Software Engineer", "Kestrel Analytics", "applied", 9, -2, None),
    ("Python Developer", "Bluegum Health", "applied", 2, 5, None),
    ("Frontend Developer (React)", "Seaview Media", "interview", 12, None, None),
    ("Junior Data Engineer", "Umthombo Energy", "rejected", 20, None, None),
    ("IT Support and Web Developer", "Northgate Schools", "saved", None, None, 2),
    ("Backend Developer Intern", "Pebble Logistics", "skipped", None, None, None),
]
conn = sqlite3.connect(db)
for title, company, status, applied_ago, follow, closing in jobs:
    applied_at = (now - timedelta(days=applied_ago)).isoformat(timespec="seconds") if applied_ago is not None else None
    conn.execute(
        """INSERT INTO jobs (created_at, raw_text, norm_hash, company, title, status, applied_at, follow_up_on, closing_date)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        (now.isoformat(), f"{title} at {company} (fictional demo advert)", f"demo-{title}", company, title, status, applied_at,
         (today + timedelta(days=follow)).isoformat() if follow is not None else None,
         (today + timedelta(days=closing)).isoformat() if closing is not None else None),
    )
conn.commit()
print("added", len(jobs))
