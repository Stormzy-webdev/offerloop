"""A bullet must not repeat its job's or project's heading (the PDF prints that above it)."""

from offerloop.cv.facts import Fact
from offerloop.domain.heading import owner_of, strip_heading

JOB = Fact(key="job.hub", kind="job", title="Analyst Programmer", employer="Example Hub", start="Apr 2024", end="Jun 2026")
PROJECT = Fact(key="proj.desk", kind="project", name="Desk Helper", stack=["TypeScript", "MCP"])
BULLET = Fact(key="job.hub.b1", kind="bullet", parent="job.hub", text="Promoted from intern to lead.")
LEAD = Fact(key="job.hub.b2", kind="bullet", parent="job.hub", text="Museum VR experience")
FACTS = {f.key: f for f in (JOB, PROJECT, BULLET, LEAD)}


def test_job_heading_is_removed():
    text = "Analyst Programmer, Example Hub (Apr 2024 – Jun 2026): promoted from intern to lead of 6."
    assert strip_heading(text, JOB) == "Promoted from intern to lead of 6."


def test_project_heading_with_stack_is_removed():
    text = "Desk Helper (TypeScript, MCP, Python): Built an MCP server with 4 tools."
    assert strip_heading(text, PROJECT) == "Built an MCP server with 4 tools."


def test_a_real_lead_in_is_kept():
    text = "Museum VR experience: co-designed the flow and tasks."
    assert strip_heading(text, JOB) == text


def test_lines_without_a_heading_are_untouched():
    assert strip_heading("Built a React dashboard: used daily by 40 people.", JOB) == "Built a React dashboard: used daily by 40 people."
    assert strip_heading("Promoted from intern to lead.", JOB) == "Promoted from intern to lead."
    assert strip_heading("Anything: at all", None) == "Anything: at all"


def test_owner_is_found_through_the_parents():
    assert owner_of(["job.hub.b1"], FACTS) == JOB
    assert owner_of(["proj.desk"], FACTS) == PROJECT
    assert owner_of(["missing"], FACTS) is None
