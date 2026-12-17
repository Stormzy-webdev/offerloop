"""Insights routes."""

from __future__ import annotations

import sqlite3

from fastapi import APIRouter, Depends

from ..insights import GapCount, skill_gaps
from ..tracking import Stats, stats
from .deps import get_db

router = APIRouter(prefix="/api/insights", tags=["insights"])


@router.get("/gaps")
def gaps(conn: sqlite3.Connection = Depends(get_db)) -> list[GapCount]:
    """The skills your saved jobs ask for most that your Master CV doesn't show."""
    return skill_gaps(conn)


@router.get("/stats")
def all_stats(conn: sqlite3.Connection = Depends(get_db)) -> Stats:
    """Applications, replies and interviews, and the "Where am I stuck?" advice. All calculated in code."""
    return stats(conn)
