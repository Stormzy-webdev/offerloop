from datetime import date

import pytest

from offerloop.domain.freshness import closing_date, freshness, parse_date_text, posted_date

PASTED = date(2026, 12, 16)


@pytest.mark.parametrize(
    "text, expected",
    [
        ("Junior Developer · Cape Town · 3 days ago · Over 100 applicants", date(2026, 12, 13)),
        ("Reposted 2 weeks ago", date(2026, 12, 2)),
        ("Posted 1 day ago", date(2026, 12, 15)),
        ("30+ days ago", date(2026, 11, 16)),
        ("Posted a month ago", date(2026, 11, 16)),
        ("posted 5 hours ago", PASTED),
        ("Posted today", PASTED),
        ("Posted yesterday", date(2026, 12, 15)),
        ("Published: 10 December 2026", date(2026, 12, 10)),
        ("Date posted: 2026-12-01", date(2026, 12, 1)),
        ("Posted on Dec 9, 2026", date(2026, 12, 9)),
        ("Listed 05/12/2026", date(2026, 12, 5)),  # day first
    ],
)
def test_posting_dates(text, expected):
    found = posted_date(text, PASTED)
    assert found is not None and found.value == expected


def test_first_mention_wins_over_similar_jobs_list():
    text = "React Developer\nPosted 2 days ago\n...\nSimilar jobs\nNode Developer · 3 weeks ago"
    assert posted_date(text, PASTED).value == date(2026, 12, 14)


def test_basis_is_the_original_phrase():
    assert posted_date("Junior Dev, 4 days ago", PASTED).basis == "4 days ago"


@pytest.mark.parametrize(
    "text",
    [
        "No date in this advert at all.",
        "You need 3 years of experience.",          # a number, but not a date
        "Closing date: 20 December 2026",            # a closing date isn't a posting date
        "Published: 31 February 2026",               # impossible date
        "Published: 10 January 2027",                # in the future: ignored
    ],
)
def test_unknown_when_not_stated(text):
    assert posted_date(text, PASTED) is None


@pytest.mark.parametrize(
    "text, expected",
    [
        ("Closing date: 20 December 2026", date(2026, 12, 20)),
        ("Applications close on 2027-01-10", date(2027, 1, 10)),
        ("Please apply by 15/01/2027", date(2027, 1, 15)),
        ("Deadline: Jan 5, 2027", date(2027, 1, 5)),
    ],
)
def test_closing_dates(text, expected):
    assert closing_date(text).value == expected


def test_no_closing_date():
    assert closing_date("Apply now!") is None


def test_parse_extracted_date_text():
    assert parse_date_text("3 days ago", PASTED) == date(2026, 12, 13)
    assert parse_date_text("20 December 2026", PASTED) == date(2026, 12, 20)
    assert parse_date_text("", PASTED) is None


@pytest.mark.parametrize(
    "posted, label",
    [(date(2026, 12, 16), "New"), (date(2026, 12, 13), "New"), (date(2026, 12, 12), "Recent"),
     (date(2026, 12, 2), "Recent"), (date(2026, 12, 1), "Old"), (None, "Unknown")],
)
def test_freshness_labels(posted, label):
    assert freshness(posted, PASTED) == label
