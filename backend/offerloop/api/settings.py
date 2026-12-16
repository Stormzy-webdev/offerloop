"""Settings and the daily Claude usage counter."""

from __future__ import annotations

import sqlite3

from fastapi import APIRouter, Depends

from ..settings import Settings, get_settings, save_settings
from ..usage import Usage, usage
from .deps import get_db

router = APIRouter(prefix="/api", tags=["settings"])


@router.get("/settings")
def read_settings(conn: sqlite3.Connection = Depends(get_db)) -> Settings:
    return get_settings(conn)


@router.put("/settings")
def write_settings(body: Settings, conn: sqlite3.Connection = Depends(get_db)) -> Settings:
    return save_settings(conn, body)


@router.get("/usage")
def read_usage(conn: sqlite3.Connection = Depends(get_db)) -> Usage:
    return usage(conn, get_settings(conn).daily_limit)
