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

from offerloop import reminders  # noqa: E402
from offerloop.main import create_app  # noqa: E402
from offerloop.paths import DataPaths  # noqa: E402
from offerloop.startup import StartupShortcut  # noqa: E402


class FakeWindows:
    """Stands in for PowerShell in reminders.py: remembers each script and whether a "task" exists."""

    def __init__(self):
        self.calls: list[tuple[str, dict[str, str]]] = []
        self.task = False

    def __call__(self, script: str, values: dict[str, str]) -> str:
        self.calls.append((script, values))
        if script == reminders._REGISTER:
            self.task = True
        elif script == reminders._REMOVE:
            self.task = False
        return "yes" if script == reminders._EXISTS and self.task else "no" if script == reminders._EXISTS else ""


@pytest.fixture(autouse=True)
def fake_windows(monkeypatch) -> FakeWindows:
    # Every test, always: no scheduled task, registry key or notification is ever real.
    fake = FakeWindows()
    monkeypatch.setattr(reminders, "run_powershell", fake)
    return fake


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
