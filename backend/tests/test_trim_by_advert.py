"""F13: the two-page trim cuts bullets that share nothing with the advert first, and never cuts a pinned bullet.
Invented person and advert (Harborlight fixture)."""

import json
from pathlib import Path

from offerloop.cv.contact import Contact
from offerloop.cv.facts import Fact, FactSet
from offerloop.domain.advert_match import advert_matcher
from offerloop.domain.factcheck import build_vocabulary
from offerloop.pdf.document import Bullet, CVDocument, Entry
from offerloop.pdf.render import TrimRules, _least_relevant
from offerloop.tailoring import apply_action

FACT_LIST = json.loads((Path(__file__).parent / "fixtures" / "harborlight_cv.json").read_text(encoding="utf-8"))["facts"]
FACTS = FactSet(facts=[Fact(**f) for f in FACT_LIST])
ASKS = ["Develop and execute unit tests", "Create and maintain documentation", "Work with React"]
TESTS = "Covered it with 101 unit and integration tests that run in CI."
README = "Wrote a README that covers setup and how to run the tests."
REACT = "Built a React dashboard that 40 dispatchers use daily."
PLAIN = "Photographed the site and tidied the shared drive."


def doc_with(*texts: str, pinned: tuple[str, ...] = ()) -> CVDocument:
    bullets = [Bullet(text=t, fact_key=f"k{i}", pinned=t in pinned) for i, t in enumerate(texts)]
    return CVDocument(contact=Contact(name="Thandi Mokoena"), projects=[Entry(key="proj.a", heading="Project A", bullets=bullets)])


def cut_order(doc: CVDocument, rules: TrimRules, relevance: list[str] | None = None) -> list[str]:
    cut = []
    while (choice := _least_relevant(doc, relevance or [], rules)) is not None:
        _, holder, bullet = choice
        holder.remove(bullet)
        cut.append(bullet.text)
    return cut


def test_matcher_finds_the_advert_topics_and_skills():
    matches = advert_matcher(ASKS, build_vocabulary(FACTS))
    assert matches(TESTS) and matches(README) and matches(REACT)
    assert not matches(PLAIN)


def test_bullets_that_share_nothing_with_the_advert_are_cut_first():
    matches = advert_matcher(ASKS, build_vocabulary(FACTS))
    # Claude ranked the test bullet least relevant (last), so without the matcher it would go first.
    relevance = ["k1", "k2", "k3", "k0"]
    doc = doc_with(TESTS, PLAIN, README, REACT)
    plain_order = cut_order(doc_with(TESTS, PLAIN, README, REACT), TrimRules(), relevance)
    assert plain_order[0] == TESTS
    advert_order = cut_order(doc, TrimRules(matches=matches), relevance)
    assert advert_order[0] == PLAIN


def test_never_trim_and_the_last_bullet_still_win():
    matches = advert_matcher(ASKS, build_vocabulary(FACTS))
    doc = doc_with(PLAIN, TESTS)
    assert cut_order(doc, TrimRules(matches=matches, never_trim=("proj.a",))) == []   # never_trim holds
    assert cut_order(doc_with(PLAIN, TESTS), TrimRules(matches=matches)) == [PLAIN]   # the last bullet stays


def test_a_pinned_bullet_is_never_cut_even_as_a_last_resort():
    doc = doc_with(PLAIN, REACT, pinned=(PLAIN,))
    rules = TrimRules()
    assert _least_relevant(doc, [], rules, relax_never_trim=True)[2].text == REACT
    doc2 = doc_with(PLAIN, REACT, TESTS, pinned=(PLAIN, REACT, TESTS))
    assert _least_relevant(doc2, [], rules, relax_never_trim=True) is None


def test_pin_and_unpin_are_saved_on_the_line(tmp_path):
    from offerloop.db import open_and_migrate
    from test_one_shot_cv import _old_style_cv
    conn = open_and_migrate(tmp_path / "t.db")
    cv = _old_style_cv(conn)
    conn.execute("INSERT INTO jobs (id, created_at, raw_text, norm_hash) VALUES (1, '', 'x', 'h')")
    conn.execute("INSERT INTO analyses (id, job_id, cache_key, prompt_version, schema_version, fact_version_id, engine, model, status, queued_at) "
                 "VALUES (1, 1, 'k', 1, 1, ?, 'e', 'm', 'done', '')", (cv.fact_version_id,))
    conn.execute("INSERT INTO tailored_cvs (id, job_id, analysis_id, fact_version_id, lines_json, updated_at) VALUES (1, 1, 1, ?, '[]', '')",
                 (cv.fact_version_id,))
    cv = apply_action(conn, cv, "l2", "pin", None, FACTS)
    assert next(ln for ln in cv.lines if ln.id == "l2").pinned
    cv = apply_action(conn, cv, "l2", "unpin", None, FACTS)
    assert not next(ln for ln in cv.lines if ln.id == "l2").pinned
