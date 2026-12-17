"""The answer bank: saved answers to the questions application forms keep asking.

Questions are seeded (migration 0003) with empty answers. You fill them in once and
copy them from any screen. Offerloop never writes an answer for you.
"""

from __future__ import annotations

import sqlite3
from datetime import datetime, timezone

from pydantic import BaseModel

ANSWER_MAX = 5000
QUESTION_MAX = 200


class Answer(BaseModel):
    id: int
    question: str
    answer: str
    position: int


def _row(row: sqlite3.Row) -> Answer:
    return Answer(id=row["id"], question=row["question"], answer=row["answer"], position=row["position"])


def list_answers(conn: sqlite3.Connection) -> list[Answer]:
    return [_row(r) for r in conn.execute("SELECT * FROM answers ORDER BY position, id").fetchall()]


def get_answer(conn: sqlite3.Connection, answer_id: int) -> Answer | None:
    row = conn.execute("SELECT * FROM answers WHERE id = ?", (answer_id,)).fetchone()
    return _row(row) if row else None


def add_answer(conn: sqlite3.Connection, question: str) -> Answer:
    question = question.strip()
    if not question or len(question) > QUESTION_MAX:
        raise ValueError(f"A question needs 1 to {QUESTION_MAX} characters.")
    position = conn.execute("SELECT COALESCE(MAX(position), 0) + 1 FROM answers").fetchone()[0]
    cursor = conn.execute("INSERT INTO answers (question, position) VALUES (?, ?)", (question, position))
    conn.commit()
    return get_answer(conn, int(cursor.lastrowid or 0))  # type: ignore[return-value]


def save_answer(conn: sqlite3.Connection, answer_id: int, text: str) -> Answer:
    text = text.strip()
    if len(text) > ANSWER_MAX:
        raise ValueError(f"An answer can be at most {ANSWER_MAX} characters.")
    conn.execute("UPDATE answers SET answer = ?, updated_at = ? WHERE id = ?",
                 (text, datetime.now(timezone.utc).isoformat(timespec="seconds"), answer_id))
    conn.commit()
    return get_answer(conn, answer_id)  # type: ignore[return-value]


def delete_answer(conn: sqlite3.Connection, answer_id: int) -> None:
    conn.execute("DELETE FROM answers WHERE id = ?", (answer_id,))
    conn.commit()
