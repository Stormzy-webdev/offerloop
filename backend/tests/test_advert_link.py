"""The advert link: found in pasted text, editable by hand, safe, and in the CSV."""

import csv
import io

from offerloop.domain.advert_link import find_advert_link, is_web_link


def test_finds_a_linkedin_job_link():
    text = "Junior Developer at Fictional Co\nApply: https://www.linkedin.com/jobs/view/123456789/?trk=x. Thanks"
    assert find_advert_link(text) == "https://www.linkedin.com/jobs/view/123456789/?trk=x"


def test_finds_a_careers_page_and_skips_other_links():
    text = "See https://fictional.example/about and https://fictional.example/careers/junior-dev for details."
    assert find_advert_link(text) == "https://fictional.example/careers/junior-dev"


def test_no_job_link_gives_empty():
    assert find_advert_link("Email jobs@fictional.example or visit https://fictional.example/about") == ""


def test_only_web_links_are_accepted():
    assert is_web_link("https://fictional.example/jobs/1")
    assert not is_web_link("javascript:alert(1)")
    assert not is_web_link("file:///C:/secret")


def new_job(client, text):
    return client.post("/api/jobs", json={"raw_text": text}).json()["job"]


def test_link_is_saved_when_the_job_is_created(client):
    job = new_job(client, "Developer at Fictional Co. https://fictional.example/careers/dev-1")
    assert job["source_url"] == "https://fictional.example/careers/dev-1"


def test_link_can_be_edited_and_cleared(client):
    job = new_job(client, "Developer at Fictional Co. Apply by email.")
    assert job["source_url"] == ""
    edited = client.patch(f"/api/jobs/{job['id']}", json={"source_url": "https://fictional.example/jobs/7"}).json()
    assert edited["source_url"] == "https://fictional.example/jobs/7"
    assert "source_url" in edited["user_edits"]
    cleared = client.patch(f"/api/jobs/{job['id']}", json={"source_url": ""}).json()
    assert cleared["source_url"] == ""


def test_a_script_link_is_refused(client):
    job = new_job(client, "Developer at Fictional Co. Apply by email.")
    response = client.patch(f"/api/jobs/{job['id']}", json={"source_url": "javascript:alert(1)"})
    assert response.status_code == 422


def test_csv_has_an_advert_link_column(client):
    new_job(client, "Developer at Fictional Co. https://fictional.example/careers/dev-1")
    rows = list(csv.reader(io.StringIO(client.get("/api/applications.csv").text.lstrip("\ufeff"))))
    assert "Advert link" in rows[0]
    assert rows[1][rows[0].index("Advert link")] == "https://fictional.example/careers/dev-1"
