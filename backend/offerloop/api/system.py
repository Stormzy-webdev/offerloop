"""The window's heartbeat, the Quit button, the daily reminder and backups."""

from __future__ import annotations

import threading

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel

from ..backup import BackupInfo, BackupRow, RestoreError, backup_info, list_backups, make_backup, restore
from ..reminders import ReminderError

router = APIRouter(prefix="/api", tags=["system"])


class SystemStatus(BaseModel):
    can_quit: bool  # False in dev mode: there the terminal stops the backend


@router.post("/heartbeat")
def heartbeat(request: Request) -> SystemStatus:
    lifecycle = request.app.state.lifecycle
    lifecycle.beat()
    return SystemStatus(can_quit=lifecycle.can_quit)


@router.get("/backups")
def read_backups(request: Request) -> BackupInfo:
    return backup_info(request.app.state.paths)


@router.post("/backups")
def back_up_now(request: Request) -> BackupInfo:
    make_backup(request.app.state.paths)
    return backup_info(request.app.state.paths)


@router.post("/system/quit")
def quit_app(request: Request) -> dict:
    lifecycle = request.app.state.lifecycle
    if not lifecycle.can_quit:
        raise HTTPException(409, "Offerloop is running in developer mode. Stop it with Ctrl+C in the terminal.")
    # Stop a moment later, so this reply still reaches the window.
    threading.Timer(0.5, lifecycle.quit).start()
    return {"ok": True}


class Reminder(BaseModel):
    on: bool   # whether the Windows scheduled task exists


@router.get("/system/reminder")
def read_reminder(request: Request) -> Reminder:
    try:
        return Reminder(on=request.app.state.reminder.is_on())
    except ReminderError as error:
        raise HTTPException(500, str(error)) from error


@router.put("/system/reminder")
def write_reminder(body: Reminder, request: Request) -> Reminder:
    """Adds or removes the scheduled task at once."""
    try:
        request.app.state.reminder.set(body.on)
    except ReminderError as error:
        raise HTTPException(500, str(error)) from error
    return body


class RestoreRequest(BaseModel):
    confirm: str


@router.get("/backups/list")
def read_backup_list(request: Request) -> list[BackupRow]:
    return list_backups(request.app.state.paths)


@router.post("/backups/{name}/restore")
def restore_backup(name: str, body: RestoreRequest, request: Request) -> dict[str, str]:
    """Replace everything with a backup. The body must say "restore", so it can't happen by accident."""
    if body.confirm != "restore":
        raise HTTPException(422, 'Send {"confirm": "restore"} to restore a backup.')
    if request.app.state.worker.busy:
        raise HTTPException(409, "Claude is working on a job. Wait for it to finish, or cancel it, then restore.")
    try:
        safety = restore(request.app.state.paths, name)
    except RestoreError as error:
        raise HTTPException(409, str(error)) from error
    return {"safety_copy": safety.name}
