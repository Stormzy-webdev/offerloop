"""Every saved job as a CSV file, to open in Excel or Google Sheets.

One row per job with its latest score, status and dates. Built from the same
list as the Jobs rail (job_list), so both always agree.
"""

from __future__ import annotations

import csv
import io
import sqlite3

from .jobview import job_list

COLUMNS = ["Title", "Company", "Location", "Status", "Score", "Verdict", "Posted", "Closes",
           "Applied", "Follow up", "Source", "Advert link", "Contact", "Notes"]

# A cell starting with one of these is run as a formula by spreadsheet apps.
# Company names and titles come from pasted adverts (untrusted text), so such
# cells get a leading apostrophe, which shows them as plain text instead.
_FORMULA_START = ("=", "+", "-", "@", "\t", "\r")


def _cell(value: object) -> str:
    text = "" if value is None else str(value)
    return "'" + text if text.startswith(_FORMULA_START) else text


def applications_csv(conn: sqlite3.Connection) -> str:
    out = io.StringIO()
    writer = csv.writer(out, lineterminator="\r\n")  # CRLF: what Excel expects
    writer.writerow(COLUMNS)
    for item in job_list(conn):
        job = item.job
        writer.writerow([_cell(v) for v in (
            job.title, job.company, job.location, job.status, item.score, item.verdict,
            job.date_posted, job.closing_date, (job.applied_at or "")[:10], job.follow_up_on,
            job.source, job.source_url, job.contact_person, job.notes,
        )])
    # The byte-order mark makes Excel read the file as UTF-8 (names with accents stay right).
    return "﻿" + out.getvalue()
