"""Answer bank routes."""

from __future__ import annotations

import sqlite3

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from ..answers import Answer, add_answer, delete_answer, get_answer, list_answers, save_answer
from .deps import get_db

router = APIRouter(prefix="/api", tags=["answers"])


class NewQuestion(BaseModel):
    question: str


class AnswerText(BaseModel):
    text: str


def _or_404(conn: sqlite3.Connection, answer_id: int) -> Answer:
    answer = get_answer(conn, answer_id)
    if answer is None:
        raise HTTPException(status_code=404, detail="Answer not found")
    return answer


@router.get("/answers")
def all_answers(conn: sqlite3.Connection = Depends(get_db)) -> list[Answer]:
    return list_answers(conn)


@router.post("/answers", status_code=201)
def new_answer(body: NewQuestion, conn: sqlite3.Connection = Depends(get_db)) -> Answer:
    try:
        return add_answer(conn, body.question)
    except ValueError as error:
        raise HTTPException(status_code=422, detail=str(error))


@router.put("/answers/{answer_id}")
def edit_answer(answer_id: int, body: AnswerText, conn: sqlite3.Connection = Depends(get_db)) -> Answer:
    _or_404(conn, answer_id)
    try:
        return save_answer(conn, answer_id, body.text)
    except ValueError as error:
        raise HTTPException(status_code=422, detail=str(error))


@router.delete("/answers/{answer_id}")
def remove_answer(answer_id: int, conn: sqlite3.Connection = Depends(get_db)) -> dict:
    _or_404(conn, answer_id)
    delete_answer(conn, answer_id)
    return {"ok": True}
