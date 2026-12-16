import json
from pathlib import Path

import pytest
from pydantic import ValidationError

from offerloop.cv.facts import Fact, FactSet

FIXTURE = json.loads((Path(__file__).parent / "fixtures" / "fictional_cv.json").read_text(encoding="utf-8"))


def fixture_facts() -> list[dict]:
    return [dict(f) for f in FIXTURE["facts"]]


def test_fixture_is_a_valid_fact_set():
    fact_set = FactSet(facts=[Fact(**f) for f in fixture_facts()])
    assert fact_set.by_key()["job.lantern.b1"].parent == "job.lantern"


def test_duplicate_keys_are_rejected():
    facts = fixture_facts() + [fixture_facts()[0]]
    with pytest.raises(ValidationError, match="Duplicate fact key: profile"):
        FactSet(facts=facts)


def test_bullet_needs_an_existing_parent():
    facts = fixture_facts() + [{"key": "job.ghost.b1", "kind": "bullet", "parent": "job.ghost", "text": "x"}]
    with pytest.raises(ValidationError, match="missing parent"):
        FactSet(facts=facts)


def test_bad_key_format_is_rejected():
    with pytest.raises(ValidationError):
        Fact(key="Job One", kind="job")


def test_approved_leaves_out_proposed_facts_and_their_bullets():
    facts = fixture_facts() + [
        {"key": "proj.new", "kind": "project", "name": "New thing", "proposed": True},
        {"key": "proj.new.b1", "kind": "bullet", "parent": "proj.new", "text": "Did a thing."},
    ]
    keys = FactSet(facts=facts).approved().by_key()
    assert "proj.new" not in keys and "proj.new.b1" not in keys
    assert "proj.recipes" in keys


def test_saving_creates_versions_and_skips_no_op_saves(client):
    assert client.get("/api/cv/facts").json() == {"version": None}

    first = client.put("/api/cv/facts", json={"facts": fixture_facts(), "note": "seed"}).json()
    again = client.put("/api/cv/facts", json={"facts": fixture_facts()}).json()
    assert again["id"] == first["id"], "saving identical facts must not create a new version"

    edited = fixture_facts()
    edited[4]["text"] = "Built a React dashboard that 45 dispatchers use daily."
    second = client.put("/api/cv/facts", json={"facts": edited, "note": "edit"}).json()
    assert second["id"] == first["id"] + 1

    # Old versions keep their original text.
    versions = client.get("/api/cv/versions").json()
    assert [v["id"] for v in versions] == [second["id"], first["id"]]
    assert client.get("/api/cv/facts").json()["version"]["facts"][4]["text"].startswith("Built a React dashboard that 45")


def test_invalid_facts_get_a_plain_error(client):
    facts = fixture_facts() + [fixture_facts()[0]]
    response = client.put("/api/cv/facts", json={"facts": facts})
    assert response.status_code == 422
    assert response.json()["detail"] == "Duplicate fact key: profile"


def test_contact_round_trip(client):
    assert client.get("/api/cv/contact").json()["name"] == ""
    client.put("/api/cv/contact", json=FIXTURE["contact"])
    saved = client.get("/api/cv/contact").json()
    assert saved == FIXTURE["contact"]
