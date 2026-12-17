"""Import saved jobs from the old job-agent app into Offerloop (one-off, safe to re-run).

    backend\\.venv\\Scripts\\python scripts\\import_old_app.py [path\\to\\old\\jobs.db]

Without a path it looks in Documents\\job-agent (and the OneDrive Documents
folder). The old database is only read. Offerloop's database is backed up to
private/backups first. Only counts are printed, never job details.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "backend"))

from offerloop.backup import make_backup  # noqa: E402
from offerloop.db import open_and_migrate  # noqa: E402
from offerloop.importer import import_old_jobs  # noqa: E402
from offerloop.paths import data_paths  # noqa: E402


def find_old_db() -> Path | None:
    homes = [Path(os.environ["USERPROFILE"]) / "Documents"]
    if os.environ.get("OneDrive"):
        homes.append(Path(os.environ["OneDrive"]) / "Documents")
    for documents in homes:
        for candidate in (documents / "job-agent" / "jobs.db", documents / "job-agent" / "job-agent" / "jobs.db"):
            if candidate.is_file():
                return candidate
    return None


def main() -> None:
    old_db = Path(sys.argv[1]) if len(sys.argv) > 1 else find_old_db()
    if old_db is None or not old_db.is_file():
        sys.exit("Couldn't find the old app's jobs.db. Pass its path as an argument.")
    paths = data_paths()
    paths.ensure()
    conn = open_and_migrate(paths.db)
    try:
        backup = make_backup(paths)
        print(f"Backed up Offerloop's database first: {backup.name}")
        result = import_old_jobs(conn, old_db)
    finally:
        conn.close()
    print(f"Imported {result.imported} jobs; {result.skipped_already_imported} were already imported.")
    for status, count in sorted(result.by_status.items()):
        print(f"  {status}: {count}")


if __name__ == "__main__":
    main()
