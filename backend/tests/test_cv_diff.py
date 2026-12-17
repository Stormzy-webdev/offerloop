"""What changed between two Master CV versions, and the dismissable banner."""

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
