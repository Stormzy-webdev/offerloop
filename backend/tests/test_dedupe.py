from offerloop.domain.dedupe import SIMILAR_AT, overlap, same_role, shingles
from offerloop.domain.normalise import text_hash

ADVERT = (
    "Lantern Logistics is hiring a Junior Developer to join our Durban team. You will build internal "
    "tools in React and Python, work with our dispatch team, and help maintain a PostgreSQL database. "
    "Requirements: 1-2 years experience, React, Python, a diploma in IT. Hybrid, three days in office."
)


def test_layout_and_case_changes_give_the_same_hash():
    assert text_hash(ADVERT) == text_hash("  " + ADVERT.upper().replace(" ", "\n  "))


def test_same_advert_with_different_site_clutter_is_similar():
    linkedin = "Home  Jobs  Messaging  Notifications\n" + ADVERT + "\nSimilar jobs: Data Analyst, Sales Rep. Show more"
    pnet = "PNet | Find jobs | Sign in\nJob details\n" + ADVERT + "\nApply now  Save job  Report this job"
    assert overlap(shingles(linkedin), shingles(pnet)) >= SIMILAR_AT


def test_different_adverts_are_not_similar():
    other = (
        "Coastal Bank needs a Senior Java Engineer in Johannesburg. Spring Boot, Kafka, microservices, "
        "five years of banking experience, on-site five days a week."
    )
    assert overlap(shingles(ADVERT), shingles(other)) < 0.2


def test_empty_text_is_never_similar():
    assert overlap(shingles(""), shingles(ADVERT)) == 0.0


def test_same_role_ignores_case_and_punctuation():
    assert same_role("Lantern Logistics (Pty) Ltd", "Junior Developer", "lantern logistics pty ltd", "junior developer")
    assert not same_role("Lantern Logistics", "Junior Developer", "Lantern Logistics", "Senior Developer")
    assert not same_role(None, "Junior Developer", "Lantern Logistics", "Junior Developer")
