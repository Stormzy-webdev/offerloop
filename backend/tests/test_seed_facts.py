import json
from pathlib import Path

import pytest
from pydantic import ValidationError

from offerloop.cv.contact import get_contact
from offerloop.cv.facts import current_version
from offerloop.db import connect, migrate
from offerloop.seed_facts import load_file

FIXTURE = Path(__file__).parent / "fixtures" / "fictional_cv.json"


@pytest.fixture
def conn(tmp_path):
    c = connect(tmp_path / "t.db")
    migrate(c)
    return c


def test_load_creates_version_and_contact(conn):
    version = load_file(conn, FIXTURE)
    assert version.id == 1
    assert get_contact(conn).name == "Thandi Mokoena"


def test_loading_same_file_twice_keeps_one_version(conn):
    load_file(conn, FIXTURE)
    assert load_file(conn, FIXTURE).id == 1


def test_bad_file_writes_nothing(conn, tmp_path):
    data = json.loads(FIXTURE.read_text(encoding="utf-8"))
    data["facts"].append({"key": "x.b1", "kind": "bullet", "parent": "nope", "text": "orphan"})
    bad = tmp_path / "bad.json"
    bad.write_text(json.dumps(data), encoding="utf-8")
    with pytest.raises(ValidationError):
        load_file(conn, bad)
    assert current_version(conn) is None
    assert get_contact(conn).name == ""
