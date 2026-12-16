"""The AIEngine interface that every way of getting an analysis goes through.

Engines:
- ClaudeCodeEngine (claude_code.py): runs `claude -p` on the user's subscription.
- ManualEngine (manual.py): the user copies the prompt into Claude themselves
  and pastes the JSON reply back (for when the usage limit is hit).
- DemoEngine (Phase 5): returns saved replies, makes no calls.
An API-key engine could be added later by implementing the same interface.

An engine only *fetches* a reply. Validation, retry, the daily limit and
caching happen once, in worker.py, so every engine gets the same checks.
"""

from __future__ import annotations

import threading
from dataclasses import dataclass, field
from typing import Literal, Protocol

ErrorKind = Literal[
    "not_installed",   # claude executable not found
    "not_logged_in",   # claude is installed but has no login
    "usage_limit",     # Pro usage limit reached
    "daily_limit",     # Offerloop's own daily call limit reached
    "timeout",
    "cancelled",
    "invalid_reply",   # reply didn't match the schema (after one retry)
    "failed",          # anything else
]


class AIError(Exception):
    """A failure explained in plain words, ready to show on screen."""

    def __init__(self, kind: ErrorKind, message: str, raw_output: str = "", resets_at: str | None = None):
        super().__init__(message)
        self.kind = kind
        self.message = message
        self.raw_output = raw_output
        self.resets_at = resets_at


@dataclass(frozen=True)
class Prompt:
    """Everything an engine needs to ask for one analysis."""

    system: str            # the rules
    user: str              # candidate facts + the job posting, wrapped as data
    schema: dict           # JSON Schema the reply must match
    model: str = "sonnet"


@dataclass
class EngineReply:
    data: object                       # parsed JSON, not yet validated
    raw_output: str                    # kept for debugging failed replies
    meta: dict = field(default_factory=dict)  # e.g. duration, token counts


class AIEngine(Protocol):
    name: str

    def run(self, prompt: Prompt, cancel: threading.Event) -> EngineReply:
        """Fetch one reply. Raise AIError on failure. Must stop soon after `cancel` is set."""
        ...
