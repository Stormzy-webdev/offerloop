"""How tailored lines become the PDF's entries: merged lead bullets, lines citing only the
project, and projects with nothing under them. Fictional facts only."""

from offerloop.cv.contact import Contact
from offerloop.cv.facts import Fact, FactSet
from offerloop.domain.factcheck import LineCheck
from offerloop.pdf.document import from_tailored
from offerloop.tailoring import CVLine, TailoredCV

FACTS = FactSet(facts=[
    Fact(key="job.hub", kind="job", title="Analyst Programmer", employer="Example Hub", start="2024", end="2026"),
    Fact(key="job.hub.b4", kind="bullet", parent="job.hub", text="Museum VR experience (heritage site with many visitors):"),
    Fact(key="job.hub.b4.b2", kind="bullet", parent="job.hub.b4", text="Co-designed the flow and built the 3D reward."),
    Fact(key="proj.tool", kind="project", name="Tool Maker", stack=["Python"]),
    Fact(key="proj.tool.b1", kind="bullet", parent="proj.tool", text="Built a tool."),
    Fact(key="proj.empty", kind="project", name="Empty Project"),
])


def line(n: int, section: str, text: str, fact_ids: list[str]) -> CVLine:
    return CVLine(id=f"l{n}", section=section, text=text, proposed_text=text, original_text=text, fact_ids=fact_ids,
                  change_type="reworded", reason="", state="accepted", check=LineCheck(ok=True))


def build(*lines: CVLine):
    cv = TailoredCV(id=1, job_id=1, analysis_id=1, fact_version_id=1, headline="", headline_check=LineCheck(ok=True),
                    lines=list(lines), updated_at="")
    return from_tailored(cv, FACTS, Contact(name="Test Person"))


def test_a_merged_lead_and_sub_point_is_one_bullet():
    doc = build(line(1, "experience", "On the Museum VR experience, co-designed the flow and built the 3D reward.",
                     ["job.hub.b4", "job.hub.b4.b2"]))
    bullets = doc.experience[0].bullets
    assert len(bullets) == 1 and not bullets[0].children
    assert bullets[0].text.startswith("On the Museum VR experience")


def test_a_sub_point_is_printed_as_its_own_flat_bullet():
    """No nested sub-bullets: one idea per bullet, never a lead with children."""
    doc = build(line(1, "experience", "Co-designed the flow and built the 3D reward.", ["job.hub.b4.b2"]))
    bullets = doc.experience[0].bullets
    assert [b.text for b in bullets] == ["Co-designed the flow and built the 3D reward."]
    assert not bullets[0].children


def test_a_line_citing_only_the_project_becomes_its_bullet():
    doc = build(line(1, "projects", "Built a tool that saves time every week.", ["proj.tool"]))
    assert doc.projects[0].bullets[0].text == "Built a tool that saves time every week."


def test_a_project_with_nothing_under_it_is_left_out():
    doc = build(line(1, "projects", "Empty Project", ["proj.empty"]), line(2, "projects", "Built a tool.", ["proj.tool.b1"]))
    assert [p.heading for p in doc.projects] == ["Tool Maker"]
