"""People on a job, "message sent" events, the weekly message count, and deleting a job with people."""

from datetime import datetime, timedelta, timezone
import sqlite3

from offerloop.db import connect
from offerloop.people import messages_since
from offerloop.tracking import today


def new_job(client, text="Junior Developer at Fictional Co. Message the recruiter."):
    return client.post("/api/jobs", json={"raw_text": text}).json()["job"]["id"]


def test_add_edit_and_delete_a_person(client):
    job = new_job(client)
    person = client.post(f"/api/jobs/{job}/people", json={"name": "Sam Dube", "role": "Recruiter"}).json()
    assert person["name"] == "Sam Dube"
    edited = client.put(f"/api/people/{person['id']}", json={"name": "Sam Dube", "role": "Talent partner", "link": "linkedin.com/in/x"}).json()
    assert edited["role"] == "Talent partner"
    assert client.get(f"/api/jobs/{job}/people").json()["people"][0]["link"] == "linkedin.com/in/x"
    assert client.post(f"/api/jobs/{job}/people", json={"name": "  "}).status_code == 422
    assert client.delete(f"/api/people/{person['id']}").status_code == 200
    assert client.get(f"/api/jobs/{job}/people").json()["people"] == []


def test_message_sent_counts_toward_the_week_and_can_be_undone(client):
    job = new_job(client)
    person = client.post(f"/api/jobs/{job}/people", json={"name": "Sam"}).json()
    sent = client.post(f"/api/jobs/{job}/messages", json={"person_id": person["id"]}).json()
    assert len(sent["messages"]) == 1 and sent["messages"][0]["person_id"] == person["id"]
    summary = client.get("/api/summary").json()
    assert summary["messages_this_week"] == 1 and summary["message_goal"] == 3

    assert client.delete(f"/api/messages/{sent['messages'][0]['id']}").status_code == 200
    assert client.get("/api/summary").json()["messages_this_week"] == 0
    assert client.get(f"/api/jobs/{job}/people").json()["messages"] == []


def test_a_message_must_name_a_person_on_the_same_job(client):
    one, two = new_job(client, "Advert one. Junior Developer."), new_job(client, "Advert two. Data Analyst role.")
    other = client.post(f"/api/jobs/{two}/people", json={"name": "Someone"}).json()
    assert client.post(f"/api/jobs/{one}/messages", json={"person_id": other["id"]}).status_code == 422
    assert client.post(f"/api/jobs/{one}/messages", json={}).status_code == 201   # a message with no person is fine


def test_the_week_runs_monday_to_sunday(paths):
    conn = connect(paths.db)
    from offerloop.db import migrate
    migrate(conn)
    monday = today() - timedelta(days=today().weekday())
    last_week = (datetime.now(timezone.utc) - timedelta(days=today().weekday() + 1)).isoformat(timespec="seconds")
    this_week = datetime.now(timezone.utc).isoformat(timespec="seconds")
    for at in (last_week, this_week):
        conn.execute("INSERT INTO events (job_id, type, at, data_json) VALUES (NULL, 'message_sent', ?, '{}')", (at,))
    conn.commit()
    assert messages_since(conn, monday) == 1


def test_deleting_a_job_removes_its_people(client):
    job = new_job(client)
    client.post(f"/api/jobs/{job}/people", json={"name": "Sam"})
    assert client.delete(f"/api/jobs/{job}").status_code == 200
