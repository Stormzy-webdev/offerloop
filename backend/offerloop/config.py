"""Reads the tunable files in config/ (banned words now; weights etc. in 1d)."""

from __future__ import annotations

from functools import cache

from .paths import CONFIG_DIR


@cache
def banned_words() -> tuple[str, ...]:
    lines = (CONFIG_DIR / "banned_words.txt").read_text(encoding="utf-8").splitlines()
    return tuple(line.strip().lower() for line in lines if line.strip() and not line.startswith("#"))
