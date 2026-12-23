"""The answer bank: seeded questions with empty answers, editable, with your own questions."""


def test_seeded_questions_have_empty_answers(client):
    answers = client.get("/api/answers").json()
    questions = [a["question"] for a in answers]
    assert "Salary expectation" in questions and "Notice period" in questions
    assert all(a["answer"] == "" for a in answers)      # never invented


def test_edit_add_and_delete(client):
    first = client.get("/api/answers").json()[0]
    saved = client.put(f"/api/answers/{first['id']}", json={"text": "  One month.  "}).json()
    assert saved["answer"] == "One month."

    added = client.post("/api/answers", json={"question": "Do you have a driver's licence?"}).json()
    assert added["answer"] == "" and added["position"] > first["position"]
    assert client.get("/api/answers").json()[-1]["id"] == added["id"]

    assert client.delete(f"/api/answers/{added['id']}").status_code == 200
    assert client.delete(f"/api/answers/{added['id']}").status_code == 404


def test_limits(client):
    first = client.get("/api/answers").json()[0]
    assert client.put(f"/api/answers/{first['id']}", json={"text": "x" * 5001}).status_code == 422
    assert client.post("/api/answers", json={"question": "   "}).status_code == 422
    assert client.put("/api/answers/9999", json={"text": "hi"}).status_code == 404


def test_seed_wording_is_generic(client):
    questions = [a["question"] for a in client.get("/api/answers").json()]
    assert "Why are you moving into software?" in questions
    assert not any("moving from" in q for q in questions)


def test_migration_0005_renames_old_wording(tmp_path):
    """A database seeded before the wording change gets the generic question."""
    import sqlite3
    from offerloop import db

    conn = sqlite3.connect(tmp_path / "old.db")
    db.migrate(conn)
    conn.execute("UPDATE answers SET question = 'Why are you moving from games into software?' WHERE position = 5")
    conn.execute("DELETE FROM schema_migrations WHERE version = 5")
    conn.commit()
    db.migrate(conn)
    assert conn.execute("SELECT question FROM answers WHERE position = 5").fetchone()[0] == "Why are you moving into software?"
