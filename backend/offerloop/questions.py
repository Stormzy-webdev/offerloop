"""Questions about things the user probably has but that aren't in their facts.

Claude suggests them (ask_user in the reply). Each question is stored once,
by its normalised text, so the same question is never asked twice:
- "yes" with a short description adds a new fact (a new master CV version),
- "no" is remembered too.
"""

from __future__ import annotations

import sqlite3
from datetime import datetime, timezone

from pydantic import BaseModel

from .ai.schema import AskUser
from .cv.facts import Fact, FactSet, current_version, save_version
from .domain.normalise import normalise_text


class Question(BaseModel):
    id: int
    question: str
    answer: str | None


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def store_questions(conn: sqlite3.Connection, asked: list[AskUser]) -> None:
    for item in asked:
        conn.execute(
            "INSERT INTO fact_questions (question_norm, question, asked_at) VALUES (?, ?, ?) "
            "ON CONFLICT (question_norm) DO NOTHING",
            (normalise_text(item.question), item.question, _now()),
        )
    conn.commit()


def open_questions(conn: sqlite3.Connection, asked: list[AskUser]) -> list[Question]:
    """The questions from this analysis that haven't been answered yet."""
    result = []
    for item in asked:
        row = conn.execute("SELECT * FROM fact_questions WHERE question_norm = ?", (normalise_text(item.question),)).fetchone()
        if row and row["answer"] is None:
            result.append(Question(id=row["id"], question=row["question"], answer=None))
    return result


class QuestionError(Exception):
    pass


def answer_question(conn: sqlite3.Connection, question_id: int, answer: str, fact_text: str | None) -> str | None:
    """Record the answer. For "yes", add the user's description as a new fact. Returns the new fact key."""
    row = conn.execute("SELECT * FROM fact_questions WHERE id = ?", (question_id,)).fetchone()
    if row is None:
        raise QuestionError("Question not found.")
    new_key = None
    if answer == "yes":
        if not fact_text or not fact_text.strip():
            raise QuestionError("Describe it in a short line, so it can become a fact.")
        version = current_version(conn)
        facts = list(version.facts) if version else []
        used = {f.key for f in facts}
        n = 1
        while f"extra.confirmed{n}" in used:
            n += 1
        new_key = f"extra.confirmed{n}"
        facts.append(Fact(key=new_key, kind="extra", label="Confirmed", text=fact_text.strip()))
        save_version(conn, FactSet(facts=facts), f"Added from question: {row['question']}")
    conn.execute(
        "UPDATE fact_questions SET answer = ?, created_fact_key = ?, answered_at = ? WHERE id = ?",
        (answer, new_key, _now(), question_id),
    )
    conn.commit()
    return new_key
