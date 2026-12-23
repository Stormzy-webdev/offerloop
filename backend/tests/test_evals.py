"""The evaluation helpers (scoring, report, compare). No Claude: replies come from the scripted engine."""

from __future__ import annotations

from pathlib import Path

from offerloop.evals import EvalReport, EvalRow, compare, load_report, render_markdown, save_report, score_view
from test_analysis_flow import make_client  # noqa: F401  (a fixture)
from test_one_shot_cv import analyse, bad_reply, good_reply

EVAL_ADVERTS = sorted((Path(__file__).parent / "fixtures" / "evals").glob("*.txt"))


def test_a_clean_reply_scores_no_broken_rules(make_client):
    engine, view = analyse(make_client, good_reply(), accept=True)
    row = score_view("good", view, calls=len(engine.prompts), seconds=12.4)
    assert (row.calls, row.hard_failures, row.blocked_lines, row.seconds) == (1, 0, 0, 12)
    assert 5 < row.profile_words <= 60


def test_a_reply_that_stays_broken_scores_the_failures(make_client):
    engine, view = analyse(make_client, bad_reply(), accept=True)
    row = score_view("bad", view, calls=len(engine.prompts), seconds=30)
    assert row.calls == 2 and row.hard_failures >= 2
    assert any("first person" in p for p in row.problems)


def _report(version: str, rows: list[EvalRow]) -> EvalReport:
    return EvalReport(prompt_version=version, model="sonnet", made_on="2026-12-23", rows=rows)


def _row(advert: str, **changes) -> EvalRow:
    base = dict(advert=advert, calls=1, seconds=20, hard_failures=0, blocked_lines=0, profile_words=40, left_out=3)
    return EvalRow(**{**base, **changes})


def test_markdown_report_lists_every_advert_and_the_totals():
    text = render_markdown(_report("9", [_row("one"), _row("two", calls=2, hard_failures=1, problems=["The headline is missing."])]))
    assert "# Prompt v9 on sonnet" in text and "| one |" in text and "| two |" in text
    assert "3 Claude calls" in text and "1 needed the retry" in text and "two: The headline is missing." in text


def test_compare_says_better_and_worse_and_ignores_timing():
    old = _report("9", [_row("one", calls=2, hard_failures=2), _row("two", left_out=1)])
    new = _report("10", [_row("one", seconds=99), _row("two", left_out=4)])
    text = compare(old, new)
    assert "Calls 2 -> 1 (better)" in text and "Rules broken 2 -> 0 (better)" in text
    assert "Left out 1 -> 4 (worse)" in text and "Seconds 20 -> 99" in text and "99 (" not in text
    assert "2 numbers better, 1 worse" in text


def test_reports_round_trip_through_a_file(tmp_path):
    report = _report("9", [_row("one")])
    path = save_report(report, tmp_path)
    assert load_report(path) == report and path.with_suffix(".md").is_file()


def test_there_are_five_invented_adverts_for_the_live_run():
    assert len(EVAL_ADVERTS) == 5
    for advert in EVAL_ADVERTS:
        assert len(advert.read_text(encoding="utf-8").split()) > 40
