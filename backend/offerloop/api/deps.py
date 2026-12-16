"""Shared FastAPI dependencies."""

from __future__ import annotations

import sqlite3
from collections.abc import Iterator

from fastapi import Request

from ..db import connect


def get_db(request: Request) -> Iterator[sqlite3.Connection]:
    """One database connection per request, closed afterwards.

    The schema is already migrated at startup, so this only opens the file.
    """
    conn = connect(request.app.state.paths.db)
    try:
        yield conn
    finally:
        conn.close()
