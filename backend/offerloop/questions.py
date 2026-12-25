"""Questions about things the user probably has but that aren't in their facts.

Claude suggests them (ask_user in the reply). Each question is stored once,
by its normalised text, so the same question is never asked twice:
- "yes" with a short description adds a new fact (a new master CV version),
- "no" is remembered too.
"""

from __future__ import annotations

import re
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
    """The questions from this analysis that haven't been answered yet.

    A question worded differently from one you already answered (Claude rephrases them)
    counts as answered too, so you aren't asked the same thing again.
    """
    done = [question for question, _ in answered_questions(conn, limit=500)]
    result = []
    for item in asked:
        row = conn.execute("SELECT * FROM fact_questions WHERE question_norm = ?", (normalise_text(item.question),)).fetchone()
        if row and row["answer"] is None and not any(similar(item.question, earlier) for earlier in done):
            result.append(Question(id=row["id"], question=row["question"], answer=None))
    return result


class OpenQuestion(Question):
    asked: int   # how many times it came up, counting reworded versions


class AnsweredFact(BaseModel):
    """A Master CV fact that was saved as the answer to one of Claude's questions."""

    question: str
    thin: bool   # it reads as a reply ("Yes"), not as a CV line, so tailoring can't use it


class QuestionBoard(BaseModel):
    open: list[OpenQuestion]
    answered: dict[str, AnsweredFact]   # by fact key


_YES = re.compile(r"^\s*(yes|yeah|yep)\b[\s,.!:;-]*(i (have|did|do|would|am|was|can)\b[\s,.!:;-]*)?", re.IGNORECASE)


def is_thin(text: str) -> bool:
    """Too little to use on a CV: "Yes", "Yes I have, that was normal practice", or under four words.

    An answer that starts with "Yes" is judged on what follows, and needs a bit more to count as a real one.
    """
    rest = _YES.sub("", text)
    return len(rest.split()) < (4 if rest == text else 6)


def question_board(conn: sqlite3.Connection) -> QuestionBoard:
    """Every open question across all jobs, most asked first, and the question behind each answered fact.

    Reworded versions count as one question (newest wording shown), so one answer settles all of them.
    """
    rows = conn.execute("SELECT * FROM fact_questions ORDER BY id DESC").fetchall()
    done = [row["question"] for row in rows if row["answer"] is not None]
    board: list[OpenQuestion] = []
    for row in rows:
        if row["answer"] is not None or any(similar(row["question"], earlier) for earlier in done):
            continue
        same = next((q for q in board if similar(q.question, row["question"])), None)
        if same:
            same.asked += 1
        else:
            board.append(OpenQuestion(id=row["id"], question=row["question"], answer=None, asked=1))
    board.sort(key=lambda q: -q.asked)   # a stable sort: newest first among equals

    version = current_version(conn)
    texts = {f.key: f.text for f in version.facts if f.kind == "extra"} if version else {}
    answered = {row["created_fact_key"]: AnsweredFact(question=row["question"], thin=is_thin(texts[row["created_fact_key"]]))
                for row in rows if row["created_fact_key"] in texts}
    return QuestionBoard(open=board, answered=answered)


class QuestionError(Exception):
    pass


def answer_question(conn: sqlite3.Connection, question_id: int, answer: str, fact_text: str | None,
                    place: str | None = None) -> str | None:
    """Record the answer. For "yes", add the user's description as a new fact. Returns the new fact key.

    With `place` (a job or project key) the answer becomes a bullet under that job or project,
    so it sits on the CV where it belongs; without it, it's a standalone "Confirmed" fact.
    """
    row = conn.execute("SELECT * FROM fact_questions WHERE id = ?", (question_id,)).fetchone()
    if row is None:
        raise QuestionError("Question not found.")
    new_key = None
    if answer == "yes":
        text = (fact_text or "").strip()
        # It becomes a line Claude can use on your CV, so "yes" alone isn't enough: say what you did.
        if is_thin(text):
            raise QuestionError("Write what you did as a CV line, for example: \"Wrote the README for each of my "
                                "GitHub projects.\" A plain yes can't go on a CV.")
        version = current_version(conn)
        facts = list(version.facts) if version else []
        # Keys of removed answers stay taken: reusing one would tie the new fact to the old question.
        used = {f.key for f in facts}
        used |= {r["created_fact_key"] for r in conn.execute("SELECT created_fact_key FROM fact_questions WHERE created_fact_key IS NOT NULL")}
        n = 1
        while f"extra.confirmed{n}" in used:
            n += 1
        owner = next((f for f in facts if f.key == place and f.kind in ("job", "project")), None) if place else None
        if owner is not None:
            n = 1
            while f"{owner.key}.b{n}" in used:
                n += 1
            new_key = f"{owner.key}.b{n}"
            facts.append(Fact(key=new_key, kind="bullet", parent=owner.key, text=text))
        else:
            new_key = f"extra.confirmed{n}"
            facts.append(Fact(key=new_key, kind="extra", label="Confirmed", text=text))
        save_version(conn, FactSet(facts=facts), f"Added from question: {row['question']}")
    conn.execute(
        "UPDATE fact_questions SET answer = ?, created_fact_key = ?, answered_at = ? WHERE id = ?",
        (answer, new_key, _now(), question_id),
    )
    conn.commit()
    return new_key


# Words too common to tell two questions apart.
_STOP = {"have", "your", "you", "used", "with", "such", "from", "that", "this", "them", "ever", "any", "for",
         "and", "the", "for", "example", "projects", "project", "work", "while", "something", "like", "other"}


def _words(question: str) -> set[str]:
    return {w for w in re.findall(r"[a-z0-9+#.]+", question.lower()) if len(w) >= 3 and w not in _STOP}


def similar(a: str, b: str, at: float = 0.6) -> bool:
    """Claude rewords a question each time it asks it. Two questions are the same if most of the
    shorter one's meaningful words are in the other (overlap coefficient)."""
    wa, wb = _words(a), _words(b)
    if not wa or not wb:
        return False
    return len(wa & wb) / min(len(wa), len(wb)) >= at


def answered_questions(conn: sqlite3.Connection, limit: int = 40) -> list[tuple[str, str]]:
    """(question, answer) pairs you've answered, newest first: sent to Claude so it doesn't ask again."""
    rows = conn.execute("SELECT question, answer FROM fact_questions WHERE answer IS NOT NULL ORDER BY answered_at DESC LIMIT ?",
                        (limit,)).fetchall()
    return [(r["question"], r["answer"]) for r in rows]