"""Shared test setup.

Every test gets its own temporary data folder, so tests never read or
write the real `private/` folder.
"""

from __future__ import annotations

import os

# TestClient addresses the app as "testserver"; the local-only guard (guard.py) must let that through.
os.environ.setdefault("OFFERLOOP_EXTRA_HOSTS", "testserver")
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

# Make `import offerloop` work when pytest runs from the project root.
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from offerloop.main import create_app  # noqa: E402
from offerloop.paths import DataPaths  # noqa: E402
from offerloop.startup import StartupShortcut  # noqa: E402


@pytest.fixture
def paths(tmp_path: Path) -> DataPaths:
    p = DataPaths(tmp_path / "data")
    p.ensure()
    return p


@pytest.fixture
def client(paths: DataPaths):
    # A temporary Startup folder, so no test ever touches the real one.
    with TestClient(create_app(paths, startup=StartupShortcut(paths.root / "startup"))) as c:
        yield c
