"""Load master CV facts and contact details from a JSON file.

    backend\\.venv\\Scripts\\python -m offerloop.seed_facts private\\facts.json

The file looks like backend/tests/fixtures/fictional_cv.json:
{"contact": {...}, "facts": [...]}. It is validated in full before anything
is written. Loading the same file twice does nothing the second time;
loading a changed file stores a new version (old versions are kept).
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .cv.contact import Contact, save_contact
from .cv.facts import Fact, FactSet, FactVersion, save_version
from .db import open_and_migrate
from .paths import data_paths


def load_file(conn, path: Path, note: str = "Loaded from file") -> FactVersion:
    data = json.loads(path.read_text(encoding="utf-8"))
    # Validate everything first, so a mistake in the file writes nothing.
    fact_set = FactSet(facts=[Fact.model_validate(f) for f in data["facts"]])
    contact = Contact.model_validate(data.get("contact", {}))
    version = save_version(conn, fact_set, note)
    save_contact(conn, contact)
    return version


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("file", type=Path)
    parser.add_argument("--note", default="Loaded from file")
    args = parser.parse_args(argv)

    paths = data_paths()
    paths.ensure()
    conn = open_and_migrate(paths.db)
    try:
        version = load_file(conn, args.file, args.note)
    finally:
        conn.close()
    proposed = sum(1 for f in version.facts if f.proposed)
    print(f"Master CV is now version {version.id}: {len(version.facts)} facts, {proposed} waiting for approval.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
