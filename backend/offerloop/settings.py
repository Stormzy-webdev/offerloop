"""User settings, stored as key/value JSON in the settings table.

Defaults live here, so a fresh database works without any setup and a
new setting needs no migration.
"""

from __future__ import annotations

import json
import sqlite3
from typing import Literal

from pydantic import BaseModel, Field

Model = Literal["sonnet", "haiku", "opus"]


class Settings(BaseModel):
    # Sonnet: careful enough to follow the strict "don't invent" tailoring
    # rules, and much lighter on Pro limits than Opus. See the Phase 1 plan.
    model: Model = "sonnet"
    daily_limit: int = Field(default=15, ge=1, le=200)
    weekly_goal_applications: int = Field(default=8, ge=0, le=100)
    weekly_goal_messages: int = Field(default=3, ge=0, le=100)
    theme: Literal["dark", "light"] = "dark"
    start_with_windows: bool = False


def get_settings(conn: sqlite3.Connection) -> Settings:
    stored = {row["key"]: json.loads(row["value_json"]) for row in conn.execute("SELECT * FROM settings")}
    # Unknown keys (from an older version) are ignored; missing ones use defaults.
    known = {k: v for k, v in stored.items() if k in Settings.model_fields}
    return Settings(**known)


def save_settings(conn: sqlite3.Connection, settings: Settings) -> Settings:
    conn.executemany(
        "INSERT INTO settings (key, value_json) VALUES (?, ?) ON CONFLICT (key) DO UPDATE SET value_json = excluded.value_json",
        [(key, json.dumps(value)) for key, value in settings.model_dump().items()],
    )
    conn.commit()
    return get_settings(conn)
