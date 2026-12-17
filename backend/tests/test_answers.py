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
