"""Settings and the daily Claude usage counter."""

from __future__ import annotations

import sqlite3

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel

from ..ai.claude_code import INSTALL_HELP, check_subscription_login, find_claude
from ..ai.engine import AIError
from ..settings import Settings, get_settings, save_settings
from ..startup import StartupError
from ..usage import Usage, usage
from .deps import get_db

router = APIRouter(prefix="/api", tags=["settings"])


@router.get("/settings")
def read_settings(conn: sqlite3.Connection = Depends(get_db)) -> Settings:
    return get_settings(conn)


@router.put("/settings")
def write_settings(body: Settings, request: Request, conn: sqlite3.Connection = Depends(get_db)) -> Settings:
    # "Start with Windows" is a real shortcut, so change it before saving the
    # setting: if Windows refuses, the setting stays as it was.
    if body.start_with_windows != get_settings(conn).start_with_windows:
        try:
            request.app.state.startup.set(body.start_with_windows)
        except StartupError as error:
            raise HTTPException(500, str(error)) from error
    return save_settings(conn, body)


@router.get("/usage")
def read_usage(conn: sqlite3.Connection = Depends(get_db)) -> Usage:
    return usage(conn, get_settings(conn).daily_limit)


class ClaudeStatus(BaseModel):
    ok: bool
    message: str


@router.get("/claude-status")
def claude_status() -> ClaudeStatus:
    """Is Claude Code installed and logged in with the subscription? Makes no model call."""
    exe = find_claude()
    if exe is None:
        return ClaudeStatus(ok=False, message=INSTALL_HELP)
    try:
        check_subscription_login(exe)
    except AIError as error:
        return ClaudeStatus(ok=False, message=error.message)
    return ClaudeStatus(ok=True, message="Claude Code is connected to your Claude subscription. No API billing.")
