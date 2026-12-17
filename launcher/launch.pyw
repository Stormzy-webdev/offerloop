"""Offerloop's desktop launcher. The desktop shortcut runs this with pythonw.exe
(the .pyw version of Python that never opens a console window).

1. If Offerloop is already running, just open its window. Never start a second copy.
2. Otherwise start the backend hidden, wait until its health check answers,
   then open the window.
3. If anything goes wrong, show a normal Windows message box saying what
   happened and where the log is. Never fail silently.

The window is a browser in "app mode" (no tabs or address bar): Brave first,
then Edge, then Chrome. If none is found, the default browser opens.

Only the Python standard library is used here, so this works before or
without the backend's packages being importable.
"""

from __future__ import annotations

import ctypes
import json
import logging
import os
import secrets
import subprocess
import sys
import time
import urllib.request
import webbrowser
from logging.handlers import RotatingFileHandler
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BACKEND = ROOT / "backend"
PYTHONW = BACKEND / ".venv" / "Scripts" / "pythonw.exe"
DATA = Path(os.environ.get("OFFERLOOP_DATA_DIR") or ROOT / "private")
RUN_FILE = DATA / "run.json"
LOG_DIR = DATA / "logs"
START_TIMEOUT_SECONDS = 60  # the first start after boot can be slow (antivirus scans)

log = logging.getLogger("offerloop.launcher")


# ---- small helpers ------------------------------------------------------------
def message_box(text: str) -> None:
    """A plain Windows error box (MB_ICONERROR). ctypes calls user32 directly."""
    ctypes.windll.user32.MessageBoxW(None, text, "Offerloop", 0x10)


def read_run_file() -> dict | None:
    try:
        return json.loads(RUN_FILE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def is_offerloop(info: dict) -> bool:
    """Does the program on that port answer with the token from run.json?

    The token is random per backend process, so a different program on the
    same port (or an old run.json) can't be mistaken for Offerloop.
    """
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{info['port']}/api/health", timeout=2) as reply:
            health = json.load(reply)
    except (OSError, ValueError, KeyError):
        return False
    return health.get("token") == info.get("token")


def find_browser() -> Path | None:
    env = os.environ.get
    places = [
        # Brave first: it's the main browser on this machine.
        (env("ProgramFiles"), r"BraveSoftware\Brave-Browser\Application\brave.exe"),
        (env("ProgramFiles(x86)"), r"BraveSoftware\Brave-Browser\Application\brave.exe"),
        (env("LOCALAPPDATA"), r"BraveSoftware\Brave-Browser\Application\brave.exe"),
        (env("ProgramFiles(x86)"), r"Microsoft\Edge\Application\msedge.exe"),
        (env("ProgramFiles"), r"Microsoft\Edge\Application\msedge.exe"),
        (env("ProgramFiles"), r"Google\Chrome\Application\chrome.exe"),
        (env("ProgramFiles(x86)"), r"Google\Chrome\Application\chrome.exe"),
        (env("LOCALAPPDATA"), r"Google\Chrome\Application\chrome.exe"),
    ]
    for base, rest in places:
        if base and (Path(base) / rest).is_file():
            return Path(base) / rest
    return None


def open_window(port: int) -> None:
    url = f"http://127.0.0.1:{port}/"
    if os.environ.get("OFFERLOOP_NO_WINDOW"):  # used when testing the launcher
        log.info("Not opening a window (OFFERLOOP_NO_WINDOW): %s", url)
        return
    browser = find_browser()
    if browser:
        log.info("Opening %s in %s", url, browser.name)
        subprocess.Popen([str(browser), f"--app={url}", "--start-maximized"])
    else:
        log.info("No Brave, Edge or Chrome found; opening the default browser")
        webbrowser.open(url)


def single_launcher() -> bool:
    """False if another launcher is already starting Offerloop (double-click twice).

    A named mutex is a Windows lock that disappears when this process ends.
    """
    ctypes.windll.kernel32.CreateMutexW(None, False, "Local\\OfferloopLauncher")
    return ctypes.windll.kernel32.GetLastError() != 183  # 183 = ERROR_ALREADY_EXISTS


def log_tail(lines: int = 8) -> str:
    try:
        return "\n".join((LOG_DIR / "backend.log").read_text(encoding="utf-8").splitlines()[-lines:])
    except OSError:
        return ""


# ---- the steps ------------------------------------------------------------------
def start_backend() -> int:
    """Start the backend hidden and wait until it answers. Returns its port."""
    if not PYTHONW.is_file():
        raise RuntimeError(f"Offerloop isn't set up yet: {PYTHONW} is missing.\n\nRun setup.ps1 in the launcher folder first.")
    RUN_FILE.unlink(missing_ok=True)  # an old file from a crash; it would confuse the wait below
    # Our own token for this backend: run.json must come back with it. (Not the
    # process ID: the venv's pythonw.exe starts the real Python as a child.)
    token = secrets.token_hex(16)
    flags = subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP | subprocess.CREATE_NO_WINDOW
    process = subprocess.Popen(
        [str(PYTHONW), "-m", "offerloop.serve"],
        cwd=BACKEND,
        env=os.environ | {"OFFERLOOP_TOKEN": token},
        creationflags=flags,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    log.info("Started backend, pid %s", process.pid)
    deadline = time.monotonic() + START_TIMEOUT_SECONDS
    while time.monotonic() < deadline:
        if process.poll() is not None:
            raise RuntimeError(f"The backend stopped while starting (exit code {process.returncode}).\n\n{log_tail()}")
        info = read_run_file()
        if info and info.get("token") == token and is_offerloop(info):
            return info["port"]
        time.sleep(0.3)
    raise RuntimeError(f"The backend didn't answer within {START_TIMEOUT_SECONDS} seconds.\n\n{log_tail()}")


def main() -> None:
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    handler = RotatingFileHandler(LOG_DIR / "launcher.log", maxBytes=500_000, backupCount=2, encoding="utf-8")
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
    logging.basicConfig(level=logging.INFO, handlers=[handler])

    try:
        info = read_run_file()
        if info and is_offerloop(info):
            log.info("Already running on port %s", info["port"])
            open_window(info["port"])
            return
        if not single_launcher():
            log.info("Another launcher is already starting Offerloop")
            return
        open_window(start_backend())
    except Exception as error:  # anything at all: show it, never fail silently
        log.exception("Launch failed")
        message_box(f"Offerloop couldn't start.\n\n{error}\n\nLogs: {LOG_DIR}")
        sys.exit(1)


if __name__ == "__main__":
    main()
