"""The one-shot tailoring rules: Claude's reply is repaired and checked in code, sent back once if it
still breaks a rule, and whatever remains is shown. Uses an invented advert (Harborlight Systems) with
the same kinds of duties as a real junior software engineer ad, and an invented person. No real CV here."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from offerloop.ai.engine import EngineReply
from offerloop.ai.prompt import build_prompt
from offerloop.ai.schema import AnalysisReply
from offerloop.config import PersonalRules
from offerloop.cv.contact import Contact
from offerloop.cv.facts import Fact, FactSet
from offerloop.domain.cvrules import Item, check_cv, check_reply, repair_reply
from offerloop.pdf.document import from_tailored
from offerloop.pdf.render import TrimRules, _least_relevant
from offerloop.tailoring import TailoredCV, build_lines, final_text
from test_analysis_flow import make_client, new_job, wait_for  # noqa: F401  (make_client is a fixture)
from test_schema import valid_reply

FIXTURES = Path(__file__).parent / "fixtures"
ADVERT = (FIXTURES / "ad_harborlight.txt").read_text(encoding="utf-8")
FACT_LIST = json.loads((FIXTURES / "harborlight_cv.json").read_text(encoding="utf-8"))["facts"]
FACTS = FactSet(facts=[Fact(**f) for f in FACT_LIST])
TITLE = "Junior Software Engineer"
BUILD_STARTS = ["built", "wrote", "develop", "implement", "creat", "design", "ship", "deploy"]


def line(ids: list[str], text: str, change: str = "unchanged") -> dict:
    return {"fact_ids": ids, "text": text, "change_type": change, "reason": "" if change == "unchanged" else "Matches the advert."}


def fact_text(key: str) -> str:
    return next(f["text"] for f in FACT_LIST if f["key"] == key)


# ---- Claude's replies: a good one that follows every rule, and a bad one that breaks several ----------

GOOD_SECTIONS = [
    ("profile", [line(
        ["profile", "skill.frontend", "skill.backend", "skill.tools", "edu.bootcamp", "edu.degree", "extra.claude"],
        "Developer who moved from museum AR work into software through a full stack bootcamp, building AI support "
        "tools with TypeScript, Node.js and Python. Degree in Biology, with software skills built through the "
        "bootcamp and tested, deployed projects. Builds with Claude Code.", "reworded")]),
    ("skills", [
        line(["skill.frontend", "skill.backend"], "Languages and frameworks: TypeScript, JavaScript (ES6+), Node.js, Express, Python, FastAPI, React", "reworded"),
        line(["skill.ai", "skill.tools"], "AI: Claude API, Model Context Protocol (MCP), prompt design, Claude Code", "reworded"),
        line(["skill.tools"], "Tools: Git, GitHub Actions, Docker Compose, Render", "reworded"),
    ]),
    ("experience", [
        line(["job.lantern.b1"], fact_text("job.lantern.b1")),
        line(["job.lantern.b2", "skill.backend"], "Built a REST API with FastAPI and PostgreSQL that replaced a shared spreadsheet.", "reworded"),
        line(["job.lantern.b3"], fact_text("job.lantern.b3")),
        line(["job.harbour.b1"], fact_text("job.harbour.b1")),
        line(["job.harbour.b2.b1", "job.harbour.b2"], "Built a Unity museum tour prototype with a 3D coin reward for completing each task.", "reworded"),
    ]),
    ("projects", [
        line(["proj.helpdesk.b1"], fact_text("proj.helpdesk.b1")),
        line(["proj.helpdesk.b2"], fact_text("proj.helpdesk.b2")),
        line(["proj.helpdesk.b3"], fact_text("proj.helpdesk.b3")),
        line(["proj.marks.b1"], fact_text("proj.marks.b1")),
        line(["proj.marks.b2"], fact_text("proj.marks.b2")),
        line(["proj.booking.b1"], fact_text("proj.booking.b1")),
        line(["proj.booking.b2"], fact_text("proj.booking.b2")),
    ]),
    ("education", [line(["edu.bootcamp"], "Full Stack Web Development Bootcamp, Codeyard Academy, 2022 to 2023"),
                   line(["edu.degree"], "Degree in Biology, Coastal University, 2018 to 2021")]),
    ("additional", [line(["extra.languages"], "Languages: English, isiZulu")]),
]
GOOD_HEADLINE = "Junior Software Engineer – TypeScript, Node.js and Python"


def make_reply(headline: str, sections: list) -> dict:
    reply = valid_reply()
    reply["job"].update({"company": "Harborlight Systems", "title": TITLE, "location": "Cape Town",
                         "contact_person": "Priya Naidoo"})
    reply["tailored_cv"] = {"headline": headline, "headline_fact_ids": ["skill.frontend", "skill.backend"],
                            "sections": [{"name": name, "items": items} for name, items in sections]}
    reply["relevance_order"] = [key for _, items in sections for item in items for key in item["fact_ids"][:1]]
    reply["best_projects"] = [{"fact_id": "proj.helpdesk", "why": "An AI support copilot.", "pitch": "I built an AI support copilot."}]
    reply["project_order"] = ["proj.helpdesk", "proj.marks", "proj.booking"]
    return reply


def good_reply() -> dict:
    return make_reply(GOOD_HEADLINE, GOOD_SECTIONS)


def bad_reply() -> dict:
    """Breaks the headline and the profile (first person, too long), and drops a whole project and the Unity
    coding bullet (code adds those back from the facts, and the Unity one comes back as a lone sub-point, which
    is a rule failure for Claude to fix). A repeated project heading is in there too: code strips it silently."""
    sections = []
    for name, items in GOOD_SECTIONS:
        items = [dict(item) for item in items]
        if name == "profile":
            items = [line(["profile", "edu.bootcamp"], "I moved from museum AR work into software through a full stack bootcamp. " + "I enjoy building things. " * 20, "reworded")]
        if name == "experience":
            items = items[:-1]   # the Unity coding bullet is left out altogether (code adds it back, as a lone sub-point)
        if name == "projects":
            items = [i for i in items if not i["fact_ids"][0].startswith("proj.booking")]   # a whole project dropped
            items[0] = line(["proj.helpdesk.b1"], "Help Desk Copilot (TypeScript, MCP): " + fact_text("proj.helpdesk.b1"), "reworded")
        sections.append((name, items))
    return make_reply("Full-stack developer – React and Python", sections)


class ScriptedEngine:
    """Plays back replies in order (the last one repeats) and keeps every prompt it was sent."""

    name = "scripted"

    def __init__(self, *replies: dict):
        self.replies, self.prompts = list(replies), []

    def run(self, prompt, cancel):
        self.prompts.append(prompt)
        data = self.replies[min(len(self.prompts), len(self.replies)) - 1]
        return EngineReply(data=data, raw_output=json.dumps(data))


def analyse(make_client, *replies: dict, accept: bool = False):
    engine = ScriptedEngine(*replies)
    client = make_client(engine, with_facts=False)
    assert client.put("/api/cv/facts", json={"facts": FACT_LIST}).status_code == 200
    job_id = new_job(client, ADVERT)
    result = wait_for(client, client.post(f"/api/jobs/{job_id}/analyse").json()["id"])
    assert result["status"] == "done", result
    if accept:   # the PDF uses a suggestion only once you accept it
        tailored = client.get(f"/api/jobs/{job_id}").json()["tailored"]
        client.post(f"/api/tailored/{tailored['id']}/accept-all")
        client.patch(f"/api/tailored/{tailored['id']}/headline", json={"action": "accept"})
    return engine, client.get(f"/api/jobs/{job_id}").json()


# ---- The whole flow -------------------------------------------------------------------------

def test_a_reply_that_breaks_rules_is_repaired_then_sent_back_once_and_the_fixed_one_passes(make_client):
    engine, view = analyse(make_client, bad_reply(), good_reply(), accept=True)

    assert len(engine.prompts) == 2                                     # one retry, no more
    retry = engine.prompts[1].user
    assert "YOUR PREVIOUS REPLY BROKE THESE RULES" in retry
    assert "headline doesn't contain the job title" in retry
    assert "first person" in retry                                      # "I moved from..."
    assert "reads as a sub-point" in retry
    assert "Missing from the CV" not in retry and "no bullets" not in retry   # code had already repaired those
    assert broken(view) == []
    assert client_lines_are_all_ok(view)
    assert view["tailored"]["headline"] == GOOD_HEADLINE


def broken(view) -> list[str]:
    """The hard rules (severity "fix") the checklist says are still broken, as plain sentences."""
    return [item["detail"] for item in view["checklist"] if item["severity"] == "fix" and not item["passed"]]


def client_lines_are_all_ok(view) -> bool:
    return all(ln["check"]["ok"] for ln in view["tailored"]["lines"])


def test_failures_that_remain_after_the_retry_are_shown(make_client):
    engine, view = analyse(make_client, bad_reply(), accept=True)       # the same bad reply twice, then accepted
    assert len(engine.prompts) == 2
    problems = " ".join(broken(view))
    assert "headline doesn't contain the job title" in problems and "first person" in problems


def test_a_clean_first_reply_needs_no_retry(make_client):
    engine, view = analyse(make_client, good_reply(), accept=True)
    assert len(engine.prompts) == 1 and broken(view) == []


def test_the_final_cv_passes_every_rule(make_client):
    _, view = analyse(make_client, bad_reply(), good_reply(), accept=True)
    cv = TailoredCV(**view["tailored"])
    doc = from_tailored(cv, FACTS, Contact(name="Thandi Mokoena"))

    # Never drop a role or project; every one has a real bullet.
    assert [e.key for e in doc.experience] == ["job.lantern", "job.harbour"]
    assert {e.key for e in doc.projects} == {"proj.helpdesk", "proj.marks", "proj.booking"}
    for entry in doc.experience + doc.projects:
        assert entry.bullets, entry.heading

    # Flat, and no bullet repeats its heading, dates or stack.
    for entry in doc.experience + doc.projects:
        for bullet in entry.bullets:
            assert not bullet.children
            assert not bullet.text.lower().startswith(entry.heading.split(" · ")[0].lower())
    assert not any("(TypeScript, MCP" in b.text for e in doc.projects for b in e.bullets)

    # The Unity bullet (a role's coding bullet) is in.
    assert any("Unity" in b.text for b in doc.experience[1].bullets)
    # Numbers kept: 43 tests, 40 dispatchers, a team of 3, 25 students.
    text = " ".join(b.text for e in doc.experience + doc.projects for b in e.bullets)
    assert all(number in text for number in ("43", "40", "team of 3", "25"))
    # Profile: one voice, within 4 lines; skills within 4 lines; headline has the job title.
    assert " I " not in f" {doc.profile} " and len(doc.profile.split()) <= 72
    assert len(doc.skills) <= 4
    assert view["tailored"]["headline"].startswith(TITLE)
    # Claude Code is in a skills line and in the profile (the advert asks for AI-assisted development).
    assert any("Claude Code" in s.text for s in doc.skills) and "Claude Code" in doc.profile
    # The degree is said positively.
    assert "Degree in Biology" in doc.profile and "not computer science" not in doc.profile.lower()


# ---- Each rule on its own --------------------------------------------------------------------

GOOD_ITEMS = [Item(name, i["text"], i["fact_ids"]) for name, items in GOOD_SECTIONS for i in items]


def failures(items, headline=GOOD_HEADLINE) -> str:
    return " | ".join(check_cv(items, headline, FACTS, TITLE))


def test_the_good_cv_passes():
    assert check_cv(GOOD_ITEMS, GOOD_HEADLINE, FACTS, TITLE) == []


def test_rule_a_bullet_repeating_its_heading_dates_or_stack_fails():
    for text in ("Junior Developer, Lantern Logistics: built a React dashboard used by 40 dispatchers",
                 "Built a React dashboard at Lantern Logistics for 40 dispatchers, Mar 2024",
                 "Help Desk Copilot (TypeScript, MCP): built an AI copilot",
                 "Help Desk Copilot built an AI copilot"):
        ids = ["proj.helpdesk.b1"] if text.startswith("Help") else ["job.lantern.b1"]
        section = "projects" if text.startswith("Help") else "experience"
        message = failures(GOOD_ITEMS + [Item(section, text, ids)])
        assert any(word in message for word in ("heading", "dates", "project name")), text


def test_rule_a_missing_job_or_project_fails():
    without = [i for i in GOOD_ITEMS if not i.fact_ids[0].startswith("proj.booking")]
    assert "Missing from the CV: Booking Platform" in failures(without)
    no_job = [i for i in GOOD_ITEMS if not i.fact_ids[0].startswith("job.harbour")]
    assert "Missing from the CV: AR Intern" in failures(no_job)


def test_rule_a_project_with_no_bullets_fails():
    only_heading = [i for i in GOOD_ITEMS if not i.fact_ids[0].startswith("proj.booking")] + [Item("projects", "Booking Platform", ["proj.booking"])]
    assert "Booking Platform has no bullets" in failures(only_heading)


def test_rule_the_headline_needs_the_job_title():
    assert "doesn't contain the job title" in failures(GOOD_ITEMS, "Full-stack developer – React")


def test_rule_the_profile_is_at_most_four_lines_and_never_says_i():
    long = [Item("profile", "Developer building tools. " * 30, ["profile"])] + [i for i in GOOD_ITEMS if i.section != "profile"]
    assert "more than 4 lines" in failures(long)
    first_person = [Item("profile", "I build web apps and my tests run in CI.", ["profile"])] + [i for i in GOOD_ITEMS if i.section != "profile"]
    assert "first person" in failures(first_person)


def test_rule_a_sub_point_is_not_a_nested_bullet():
    nested = [i for i in GOOD_ITEMS if "job.harbour.b2.b1" not in i.fact_ids] + [
        Item("experience", "Built the prototype with a 3D coin reward.", ["job.harbour.b2.b1"])]
    assert "reads as a sub-point" in failures(nested)


def test_rule_a_number_must_be_in_the_master_cv():
    bad = GOOD_ITEMS + [Item("experience", "Built a React dashboard that 400 dispatchers use daily.", ["job.lantern.b1"])]
    assert "number 400" in failures(bad)


def test_code_repairs_missing_projects_and_the_coding_bullet_without_asking_claude():
    reply = AnalysisReply.model_validate(bad_reply())
    repaired, notes = repair_reply(reply, FACTS)
    assert any("Booking Platform" in n for n in notes) and any("AR Intern" in n for n in notes)
    problems = " | ".join(check_reply(repaired, FACTS, TITLE))
    assert "Missing from the CV" not in problems and "no bullets" not in problems


def test_fallback_wording_is_the_line_own_fact_not_every_fact_it_cites():
    """The profile cites 7 facts. If it's blocked, the CV must print the Master CV profile, not all 7 joined."""
    sections = [(name, [dict(i) for i in items]) for name, items in GOOD_SECTIONS]
    sections[0][1][0]["text"] += " Knows Kubernetes."   # a claim no fact backs, so the line is blocked
    lines, _ = build_lines(AnalysisReply.model_validate(make_reply(GOOD_HEADLINE, sections)), FACTS)
    profile = next(ln for ln in lines if ln.section == "profile")
    assert profile.blocked
    assert profile.original_text == fact_text("profile")
    assert final_text(profile) == fact_text("profile")
    # A bullet falls back to its own fact's words, without the skill group it cites for "REST API".
    bullet = next(ln for ln in lines if ln.fact_ids == ["job.lantern.b2", "skill.backend"])
    assert bullet.original_text == fact_text("job.lantern.b2")
    # A skills line still falls back to its groups.
    skills = next(ln for ln in lines if ln.section == "skills")
    assert ":" in skills.original_text


def _old_style_cv(conn):
    """A stored CV made before 24 Dec: originals are every cited fact joined, skills lists included."""
    from offerloop.cv.facts import save_version
    from offerloop.tailoring import original_wording
    version = save_version(conn, FACTS, note="test")
    by_key = FACTS.approved().by_key()
    def old(ids):
        return original_wording(ids, by_key)
    def mk(n, section, ids, state="proposed", text=None):
        o = old(ids)
        return {"id": f"l{n}", "section": section, "text": text or "New wording.", "proposed_text": "New wording.",
                "original_text": o, "fact_ids": ids, "change_type": "reworded", "reason": "", "state": state,
                "check": {"ok": True, "problems": [], "flags": [], "found_in": []}}
    profile_ids = ["profile", "skill.frontend", "skill.backend", "edu.degree"]
    bullet_ids = ["job.lantern.b2", "skill.backend"]
    lines = [mk(1, "profile", profile_ids), mk(2, "experience", bullet_ids),
             mk(3, "experience", bullet_ids, state="rejected", text=old(bullet_ids)),
             mk(4, "experience", bullet_ids, state="edited", text="My own words."),
             mk(5, "skills", ["skill.frontend", "skill.backend"])]
    cv = TailoredCV(id=1, job_id=1, analysis_id=1, fact_version_id=version.id, headline=GOOD_HEADLINE,
                    headline_check={"ok": True, "problems": [], "flags": [], "found_in": []}, updated_at="", lines=lines)
    return cv


def test_old_cvs_get_their_fallback_wording_repaired_and_nothing_you_wrote(tmp_path):
    import sqlite3
    from offerloop.db import open_and_migrate
    from offerloop.tailoring import refresh_originals
    conn = open_and_migrate(tmp_path / "t.db")
    cv = _old_style_cv(conn)
    conn.execute("INSERT INTO jobs (id, created_at, raw_text, norm_hash) VALUES (1, '', 'x', 'h')")
    conn.execute("INSERT INTO analyses (id, job_id, cache_key, prompt_version, schema_version, fact_version_id, engine, model, status, queued_at) "
                 "VALUES (1, 1, 'k', 1, 1, ?, 'e', 'm', 'done', '')", (cv.fact_version_id,))
    conn.execute("INSERT INTO tailored_cvs (id, job_id, analysis_id, fact_version_id, lines_json, updated_at) VALUES (1, 1, 1, ?, '[]', '')",
                 (cv.fact_version_id,))
    cv = refresh_originals(conn, cv)
    by_id = {ln.id: ln for ln in cv.lines}
    assert by_id["l1"].original_text == fact_text("profile")           # the wall is gone
    assert by_id["l2"].original_text == fact_text("job.lantern.b2")    # no skills list on the bullet
    assert by_id["l3"].text == fact_text("job.lantern.b2")             # a rejected line shows the repaired original
    assert by_id["l4"].text == "My own words."                         # an edit is untouched
    assert ":" in by_id["l5"].original_text                            # skills lines keep their groups
    again = refresh_originals(conn, cv)
    assert [ln.original_text for ln in again.lines] == [ln.original_text for ln in cv.lines]


# ---- Trimming to two pages, and the prompt ---------------------------------------------------------

def test_trimming_follows_the_rules():
    cv = TailoredCV(id=1, job_id=1, analysis_id=1, fact_version_id=1, headline=GOOD_HEADLINE,
                    headline_check={"ok": True, "problems": [], "flags": [], "found_in": []}, updated_at="",
                    lines=[{"id": f"l{n}", "section": s, "text": i["text"], "proposed_text": i["text"], "original_text": i["text"],
                            "fact_ids": i["fact_ids"], "change_type": "unchanged", "reason": "", "state": "accepted",
                            "check": {"ok": True, "problems": [], "flags": [], "found_in": []}}
                           for n, (s, i) in enumerate(((name, i) for name, items in GOOD_SECTIONS for i in items))])
    doc = from_tailored(cv, FACTS, Contact(name="Thandi Mokoena"))
    rules = TrimRules(never_trim=("proj.helpdesk",), trim_first=("proj.booking",), build_starts=tuple(BUILD_STARTS))
    cut_from = []
    while (choice := _least_relevant(doc, [], rules)) is not None:
        entry, holder, bullet = choice
        holder.remove(bullet)
        cut_from.append(entry.key)

    assert cut_from[0] == "proj.booking"                                      # your trim-first project goes first
    assert "proj.helpdesk" not in cut_from                                    # never trimmed
    assert all(entry.bullets for entry in doc.experience + doc.projects)      # no empty headings, ever
    assert any("Unity" in b.text for b in doc.experience[1].bullets)          # a role's coding bullet is never cut


def test_the_rules_are_in_the_prompt_and_personal_ones_are_not_in_the_shared_text():
    prompt = build_prompt(ADVERT, FACTS, "sonnet", None, PersonalRules(
        degree_sentence="Degree in Biology, with software skills built through the bootcamp.", keep_near_top=["proj.helpdesk"]))
    for phrase in ("exact job title", "No nested sub-bullets", "Every project has at least one bullet", "Never drop a job or project",
                   "at most 4 lines", "no first person", "name Claude Code",
                   "a skills fact (a key starting with skill.) counts", "fold it into the parent"):
        assert phrase in prompt.system, phrase
    assert "Degree in Biology" in prompt.user and "proj.helpdesk" in prompt.user
    assert "Degree in Biology" not in prompt.system                           # your own rules stay out of the shared prompt


def test_the_rules_are_written_down_in_claude_md():
    claude_md = (Path(__file__).parents[2] / "CLAUDE.md").read_text(encoding="utf-8")
    assert "## CV tailoring rules" in claude_md and "never cut a role's coding bullet" in claude_md.lower()


def test_a_sentence_that_mentions_the_project_name_is_not_a_repeated_heading():
    mention = GOOD_ITEMS + [Item("projects", "Built a full-stack booking platform where guests search listings.", ["proj.booking.b1"])]
    assert "project name" not in failures(mention)
