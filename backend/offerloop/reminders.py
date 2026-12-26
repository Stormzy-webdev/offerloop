"""The "Daily reminder" switch: one Windows notification a day, even when Offerloop is closed.

On = a scheduled task for this user (no admin needed) that runs `python -m offerloop.remind`
at 09:00. Off = that task is removed. Whether the task exists IS the setting, so nothing is
stored in the database.

Everything Windows-specific goes through PowerShell, with values passed in environment
variables (as in startup.py): no quoting trouble, and no script is ever built from text.
"""

from __future__ import annotations

import os
import sqlite3
import subprocess
from collections.abc import Callable

from .db import available_migrations
from .paths import PROJECT_ROOT, DataPaths
from .tracking import summary

TASK_NAME = "Offerloop daily reminder"
# Windows only shows a notification for a known "app ID". We register ours when switched on.
APP_ID = "Offerloop.Reminder"
TITLE = "Offerloop"

PYTHONW = PROJECT_ROOT / "backend" / ".venv" / "Scripts" / "pythonw.exe"
BACKEND = PROJECT_ROOT / "backend"
ICON = PROJECT_ROOT / "launcher" / "offerloop.ico"
REAL_DATA = PROJECT_ROOT / "private"

_EXISTS = r"""
if (Get-ScheduledTask -TaskName $env:OL_TASK -ErrorAction SilentlyContinue) { 'yes' } else { 'no' }
"""

# StartWhenAvailable: if the PC was off at 09:00, it runs when it's next on.
# Interactive: it runs as the signed-in user, which a notification needs.
_REGISTER = r"""
$key = "HKCU:\Software\Classes\AppUserModelId\$env:OL_APPID"
$null = New-Item -Path $key -Force
$null = New-ItemProperty -Path $key -Name DisplayName -Value $env:OL_TITLE -PropertyType String -Force
$null = New-ItemProperty -Path $key -Name IconUri -Value $env:OL_ICON -PropertyType String -Force

$action = New-ScheduledTaskAction -Execute $env:OL_TARGET -Argument $env:OL_ARGS -WorkingDirectory $env:OL_DIR
$trigger = New-ScheduledTaskTrigger -Daily -At '09:00'
$settings = New-ScheduledTaskSettingsSet -StartWhenAvailable -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -ExecutionTimeLimit (New-TimeSpan -Minutes 5)
$user = [System.Security.Principal.WindowsIdentity]::GetCurrent().Name
$principal = New-ScheduledTaskPrincipal -UserId $user -LogonType Interactive -RunLevel Limited
$null = Register-ScheduledTask -TaskName $env:OL_TASK -Action $action -Trigger $trigger -Settings $settings -Principal $principal -Description 'One notification a day when something in Offerloop needs you.' -Force
"""

_REMOVE = r"""
if (Get-ScheduledTask -TaskName $env:OL_TASK -ErrorAction SilentlyContinue) {
    Unregister-ScheduledTask -TaskName $env:OL_TASK -Confirm:$false
}
$key = "HKCU:\Software\Classes\AppUserModelId\$env:OL_APPID"
if (Test-Path $key) { Remove-Item -Path $key -Recurse }
"""

# The text is added as XML text nodes, so Windows escapes it: it can never become markup.
_TOAST = r"""
$null = [Windows.UI.Notifications.ToastNotificationManager, Windows.UI.Notifications, ContentType = WindowsRuntime]
$null = [Windows.Data.Xml.Dom.XmlDocument, Windows.Data.Xml.Dom.XmlDocument, ContentType = WindowsRuntime]
$xml = New-Object Windows.Data.Xml.Dom.XmlDocument
$xml.LoadXml("<toast><visual><binding template='ToastGeneric'><text/><text/></binding></visual></toast>")
$lines = $xml.GetElementsByTagName('text')
$null = $lines.Item(0).AppendChild($xml.CreateTextNode($env:OL_TITLE))
$null = $lines.Item(1).AppendChild($xml.CreateTextNode($env:OL_TEXT))
$toast = New-Object Windows.UI.Notifications.ToastNotification $xml
[Windows.UI.Notifications.ToastNotificationManager]::CreateToastNotifier($env:OL_APPID).Show($toast)
"""


class ReminderError(Exception):
    pass


def run_powershell(script: str, values: dict[str, str]) -> str:
    """Run one of the scripts above and return what it printed. Tests replace this."""
    # Stop on the first error, so a failure gives a non-zero exit code.
    script = "$ErrorActionPreference = 'Stop'\n$ProgressPreference = 'SilentlyContinue'\n" + script
    try:
        result = subprocess.run(
            ["powershell", "-NoProfile", "-NonInteractive", "-Command", script],
            env=os.environ | values,
            capture_output=True,
            text=True,
            errors="replace",
            timeout=60,
            creationflags=subprocess.CREATE_NO_WINDOW,
        )
    except (OSError, subprocess.TimeoutExpired) as error:
        raise ReminderError(f"Couldn't run PowerShell: {error}") from error
    if result.returncode != 0:
        lines = result.stderr.strip().splitlines()
        raise ReminderError(f"Windows refused: {lines[0] if lines else 'unknown error'}")
    return result.stdout.strip()


Runner = Callable[[str, dict[str, str]], str]


class DailyReminder:
    """Turns the scheduled task on or off. Tests pass a fake runner."""

    def __init__(self, paths: DataPaths, task_name: str = TASK_NAME, app_id: str = APP_ID, run: Runner | None = None):
        self.paths = paths
        self.task_name = task_name
        self.app_id = app_id
        self._run = run

    def _powershell(self, script: str, **values: str) -> str:
        run = self._run or run_powershell
        return run(script, {"OL_TASK": self.task_name, "OL_APPID": self.app_id, **values})

    def arguments(self) -> str:
        """The command line the task gives pythonw. It doesn't see our environment
        variables, so the data folder is written into it."""
        # list2cmdline adds the quotes Windows needs around paths with spaces.
        return subprocess.list2cmdline(
            ["-m", "offerloop.remind", "--data", str(self.paths.root.resolve()), "--app-id", self.app_id]
        )

    def _is_real_data(self) -> bool:
        """There is one task per user, so a server on demo data must not touch it:
        it would point your daily reminder at invented jobs, or remove it."""
        return self.paths.root.resolve() == REAL_DATA.resolve()

    def is_on(self) -> bool:
        return self._is_real_data() and self._powershell(_EXISTS) == "yes"

    def set(self, on: bool) -> None:
        if not self._is_real_data():
            raise ReminderError("The daily reminder only works with your own data, not a demo folder.")
        if not on:
            self._powershell(_REMOVE)
            return
        try:
            self._powershell(
                _REGISTER,
                OL_TITLE=TITLE,
                OL_ICON=str(ICON),
                OL_TARGET=str(PYTHONW),
                OL_ARGS=self.arguments(),
                OL_DIR=str(BACKEND),
            )
        except ReminderError:
            # Don't leave the app ID behind if the task couldn't be made.
            try:
                self._powershell(_REMOVE)
            except ReminderError:
                pass
            raise


def show_toast(text: str, app_id: str = APP_ID, run: Runner | None = None) -> None:
    (run or run_powershell)(_TOAST, {"OL_APPID": app_id, "OL_TITLE": TITLE, "OL_TEXT": text})


# ---- what to say -------------------------------------------------------------------


def message(follow_ups: int, closing_soon: int) -> str | None:
    """Counts only, never company names: notifications can show on the lock screen."""
    parts = []
    if follow_ups:
        parts.append(f"{follow_ups} follow-up{'' if follow_ups == 1 else 's'} due")
    if closing_soon:
        parts.append(f"{closing_soon} advert{'' if closing_soon == 1 else 's'} closing soon")
    return ", ".join(parts) or None


def todays_message(paths: DataPaths) -> str | None:
    """What needs attention today, read without changing the database.

    None if nothing does, or if there's no database yet or it's from an older version
    (the app updates it the next time it's opened; we never do).
    """
    if not paths.db.is_file():
        return None
    conn = sqlite3.connect(paths.db.resolve().as_uri() + "?mode=ro", uri=True)
    conn.row_factory = sqlite3.Row
    try:
        if not conn.execute("SELECT 1 FROM sqlite_master WHERE name = 'schema_migrations'").fetchone():
            return None
        version = conn.execute("SELECT MAX(version) FROM schema_migrations").fetchone()[0] or 0
        if version < available_migrations()[-1][0]:
            return None
        # The same counts as the home screen.
        today = summary(conn)
        return message(len(today.follow_ups), today.closing_soon)
    finally:
        conn.close()
