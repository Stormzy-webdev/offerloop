"""What changed between two versions of your Master CV, in plain words.

Used for the "Your Master CV changed after this analysis" banner and, later, the
version history. Facts are matched by key: a key only in the new version was
added, only in the old one was removed, in both but different was changed.
"""

from __future__ import annotations

from pydantic import BaseModel

from ..domain.factcheck import fact_label
from .facts import FactSet

MAX_LINES = 5


class FactDiff(BaseModel):
    added: list[str] = []
    removed: list[str] = []
    changed: list[str] = []

    @property
    def empty(self) -> bool:
        return not (self.added or self.removed or self.changed)

    def touches(self, keys: set[str]) -> bool:
        """True if any of these fact keys was changed or removed (so a CV built from them is out of date)."""
        return bool(keys & (set(self.changed) | set(self.removed)))


def fact_diff(old: FactSet, new: FactSet) -> FactDiff:
    """Keys of the facts added, removed and changed (approved facts only)."""
    before, after = old.approved().by_key(), new.approved().by_key()
    return FactDiff(
        added=[k for k in after if k not in before],
        removed=[k for k in before if k not in after],
        changed=[k for k in after if k in before and after[k] != before[k]],
    )


def describe(diff: FactDiff, old: FactSet, new: FactSet) -> list[str]:
    """Short lines such as "Skills: Frontend changed", at most MAX_LINES plus "and n more"."""
    before, after = old.by_key(), new.by_key()
    lines = [f"New: {fact_label(after[k], after)}" for k in diff.added]
    lines += [f"Removed: {fact_label(before[k], before)}" for k in diff.removed]
    lines += [f"{fact_label(after[k], after)} changed" for k in diff.changed]
    if len(lines) > MAX_LINES:
        lines = lines[:MAX_LINES] + [f"and {len(lines) - MAX_LINES} more"]
    return lines
