"""Private notes on a job, and the CSV export of every job."""

import csv
import io


def new_job(client, text="Junior Developer at Fictional Co. Apply by email."):
    return client.post("/api/jobs", json={"raw_text": text}).json()["job"]


def test_notes_are_saved_and_trimmed(client):
    job = new_job(client)
    assert job["notes"] == ""
    saved = client.put(f"/api/jobs/{job['id']}/notes", json={"text": "  Spoke to Sam on the phone.  "}).json()
    assert saved["notes"] == "Spoke to Sam on the phone."
    assert client.get(f"/api/jobs/{job['id']}").json()["job"]["notes"] == "Spoke to Sam on the phone."


def test_notes_too_long_are_refused(client):
    job = new_job(client)
    response = client.put(f"/api/jobs/{job['id']}/notes", json={"text": "x" * 5001})
    assert response.status_code == 422


def test_notes_for_missing_job(client):
    assert client.put("/api/jobs/999/notes", json={"text": "hi"}).status_code == 404


def test_csv_has_a_row_per_job(client):
    job = new_job(client)
    client.put(f"/api/jobs/{job['id']}/notes", json={"text": "Follow up with Sam"})
    client.patch(f"/api/jobs/{job['id']}", json={"title": "Junior Developer", "company": "=HYPERLINK(\"x\")"})

    response = client.get("/api/applications.csv")
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/csv")
    assert "attachment" in response.headers["content-disposition"]

    text = response.content.decode("utf-8-sig")  # strips the byte-order mark
    rows = list(csv.DictReader(io.StringIO(text)))
    assert len(rows) == 1
    row = rows[0]
    assert row["Title"] == "Junior Developer"
    assert row["Status"] == "saved"
    assert row["Notes"] == "Follow up with Sam"
    # Advert text that looks like a formula is shown as plain text in Excel.
    assert row["Company"] == "'=HYPERLINK(\"x\")"


def test_pasting_the_same_advert_twice_opens_the_saved_job(client):
    text = "Junior Developer at Fictional Co. We need React and Python. Apply by email."
    first = client.post("/api/jobs", json={"raw_text": text}).json()
    again = client.post("/api/jobs", json={"raw_text": text + "  \n"}).json()   # same text, extra whitespace
    assert not first["already_saved"] and again["already_saved"]
    assert again["job"]["id"] == first["job"]["id"]
    assert len(client.get("/api/jobs").json()) == 1
