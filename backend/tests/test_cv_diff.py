"""What changed between two Master CV versions, and restoring an old one."""

import json
from pathlib import Path

from offerloop.cv.diff import describe, fact_diff
from offerloop.cv.facts import Fact, FactSet


def facts(*items: Fact) -> FactSet:
    return FactSet(facts=list(items))


A = Fact(key="skill.frontend", kind="skill", label="Frontend", items=["React"])
B = Fact(key="skill.tools", kind="skill", label="Tools", items=["Git"])


def test_added_removed_changed():
    old = facts(A, B)
    new = facts(A.model_copy(update={"items": ["React", "TypeScript"]}),
                Fact(key="skill.ai", kind="skill", label="AI", items=["MCP"]))
    diff = fact_diff(old, new)
    assert diff.added == ["skill.ai"] and diff.removed == ["skill.tools"] and diff.changed == ["skill.frontend"]
    assert diff.touches({"skill.frontend"}) and diff.touches({"skill.tools"}) and not diff.touches({"skill.ai"})
    text = describe(diff, old, new)
    assert "Skills: Frontend changed" in text and "Removed: Skills: Tools" in text and "New: Skills: AI" in text


def test_no_change_is_empty_and_long_lists_are_cut():
    assert fact_diff(facts(A), facts(A)).empty
    many = facts(*[Fact(key=f"skill.s{n}", kind="skill", label=f"S{n}", items=["x"]) for n in range(9)])
    lines = describe(fact_diff(facts(A), many), facts(A), many)
    assert len(lines) == 6 and lines[-1] == "and 5 more"  # 9 new + 1 removed = 10 lines, 5 shown


def test_version_changes_and_restore(client):
    fixture = json.loads((Path(__file__).parent / "fixtures" / "fictional_cv.json").read_text(encoding="utf-8"))
    first = client.put("/api/cv/facts", json={"facts": fixture["facts"], "note": "first"}).json()
    facts = first["facts"]
    skill = next(f for f in facts if f["kind"] == "skill")
    edited = [dict(f) for f in facts]
    next(f for f in edited if f["key"] == skill["key"])["items"] = skill["items"] + ["Brand New Tool"]
    second = client.put("/api/cv/facts", json={"facts": edited, "note": "added a tool"}).json()
    assert second["id"] != first["id"]

    assert client.get(f"/api/cv/versions/{first['id']}/changes").json() == ["The first version"]
    changes = client.get(f"/api/cv/versions/{second['id']}/changes").json()
    assert changes and "changed" in changes[0]

    restored = client.post(f"/api/cv/versions/{first['id']}/restore").json()
    assert restored["id"] not in (first["id"], second["id"])           # a new version, nothing deleted
    assert restored["note"] == f"Restored version {first['id']}"
    assert not any("Brand New Tool" in item for f in restored["facts"] for item in f["items"])
    assert len(client.get("/api/cv/versions").json()) == 3
    assert client.post("/api/cv/versions/9999/restore").status_code == 404
