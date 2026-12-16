"""Every file location the app uses, in one place.

All personal data lives under the data folder, which is `private/` in the
project root. Tests point it somewhere else with the OFFERLOOP_DATA_DIR
environment variable, so they never touch real data.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

# backend/offerloop/paths.py -> parents[2] is the project root.
PROJECT_ROOT = Path(__file__).resolve().parents[2]
CONFIG_DIR = PROJECT_ROOT / "config"
FRONTEND_DIST = PROJECT_ROOT / "frontend" / "dist"
MIGRATIONS_DIR = Path(__file__).resolve().parent / "migrations"


@dataclass(frozen=True)
class DataPaths:
    """Paths inside the private data folder."""

    root: Path

    @property
    def db(self) -> Path:
        return self.root / "offerloop.db"

    @property
    def exports(self) -> Path:
        return self.root / "exports"

    @property
    def logs(self) -> Path:
        return self.root / "logs"

    @property
    def backups(self) -> Path:
        return self.root / "backups"

    @property
    def claude_workdir(self) -> Path:
        # Claude runs in this empty folder so it doesn't pick up this
        # project's CLAUDE.md or settings.
        return self.root / "claude-workdir"

    @property
    def run_file(self) -> Path:
        # Port, process ID and token of the running backend, for the launcher.
        return self.root / "run.json"

    def ensure(self) -> None:
        """Create the folders if they don't exist yet."""
        for folder in (self.root, self.exports, self.logs, self.backups, self.claude_workdir):
            folder.mkdir(parents=True, exist_ok=True)


def data_paths() -> DataPaths:
    override = os.environ.get("OFFERLOOP_DATA_DIR")
    return DataPaths(Path(override) if override else PROJECT_ROOT / "private")
