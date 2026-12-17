"""The "Start with Windows" switch: a shortcut in the user's Startup folder.

Windows runs every shortcut in that folder at login. We make the shortcut
with PowerShell's built-in WScript.Shell COM object, so no extra Python
package is needed. Paths go in through environment variables, which avoids
any quoting trouble with spaces in folder names.
"""

from __future__ import annotations

import os
import subprocess
from pathlib import Path

from .paths import PROJECT_ROOT

SHORTCUT_NAME = "Offerloop.lnk"
PYTHONW = PROJECT_ROOT / "backend" / ".venv" / "Scripts" / "pythonw.exe"
LAUNCHER = PROJECT_ROOT / "launcher" / "launch.pyw"
ICON = PROJECT_ROOT / "launcher" / "offerloop.ico"

_MAKE_SHORTCUT = r"""
$shell = New-Object -ComObject WScript.Shell
$link = $shell.CreateShortcut($env:OL_LINK)
$link.TargetPath = $env:OL_TARGET
$link.Arguments = '"' + $env:OL_ARGS + '"'
$link.WorkingDirectory = $env:OL_DIR
$link.IconLocation = $env:OL_ICON
$link.Description = 'Offerloop'
$link.Save()
"""


class StartupError(Exception):
    pass


def default_startup_folder() -> Path:
    return Path(os.environ["APPDATA"]) / "Microsoft" / "Windows" / "Start Menu" / "Programs" / "Startup"


def make_shortcut(link: Path) -> None:
    """Create (or overwrite) a shortcut that runs the hidden launcher."""
    env = os.environ | {
        "OL_LINK": str(link),
        "OL_TARGET": str(PYTHONW),
        "OL_ARGS": str(LAUNCHER),
        "OL_DIR": str(PROJECT_ROOT),
        "OL_ICON": str(ICON),
    }
    result = subprocess.run(
        ["powershell", "-NoProfile", "-NonInteractive", "-Command", _MAKE_SHORTCUT],
        env=env,
        capture_output=True,
        text=True,
        timeout=30,
        creationflags=subprocess.CREATE_NO_WINDOW,
    )
    if result.returncode != 0 or not link.exists():
        raise StartupError(f"Couldn't create the shortcut: {result.stderr.strip() or 'unknown error'}")


class StartupShortcut:
    """Turns the Startup-folder shortcut on or off. Tests pass a temporary folder."""

    def __init__(self, folder: Path | None = None):
        self.folder = folder or default_startup_folder()

    @property
    def link(self) -> Path:
        return self.folder / SHORTCUT_NAME

    def is_on(self) -> bool:
        return self.link.exists()

    def set(self, on: bool) -> None:
        if on:
            self.folder.mkdir(parents=True, exist_ok=True)
            make_shortcut(self.link)
        else:
            self.link.unlink(missing_ok=True)
