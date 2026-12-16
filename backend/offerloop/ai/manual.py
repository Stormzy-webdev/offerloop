"""ManualEngine: for when the Pro usage limit is hit in Claude Code.

The user clicks "Copy prompt", pastes it into the Claude app (or anywhere),
and pastes the JSON reply back into Offerloop. That reply goes through the
same schema validation and fact checks as any other.
It makes no calls itself, so it doesn't count towards the daily limit.
"""

from __future__ import annotations

import json
import threading

from .engine import AIError, EngineReply, Prompt


def extract_json(text: str) -> object:
    """Parse a pasted reply, forgiving the usual extras around it.

    Chat apps often wrap JSON in ```json fences or add a sentence before it,
    so this takes everything from the first '{' to the last '}'.
    """
    start, end = text.find("{"), text.rfind("}")
    if start == -1 or end <= start:
        raise AIError("invalid_reply", "The pasted text doesn't contain a JSON object.", raw_output=text)
    try:
        return json.loads(text[start : end + 1])
    except json.JSONDecodeError as error:
        raise AIError(
            "invalid_reply",
            f"The pasted reply isn't valid JSON (line {error.lineno}, column {error.colno}). "
            "Copy the whole reply and try again.",
            raw_output=text,
        ) from error


class ManualEngine:
    name = "manual"

    def __init__(self, pasted_text: str):
        self.pasted_text = pasted_text

    def run(self, prompt: Prompt, cancel: threading.Event) -> EngineReply:
        return EngineReply(data=extract_json(self.pasted_text), raw_output=self.pasted_text)
