from offerloop.domain.title_guess import guess_title


def test_linkedin_style_clutter_is_skipped():
    text = "Skip to main content\nHome\nMy Network\nJobs\n3\nJunior Software Developer\nFictional Co · Durban\nEasy Apply\n"
    assert guess_title(text) == "Junior Software Developer"


def test_pnet_style_and_applicant_counts():
    text = "\n  \nBack to results\n31 applicants\nBackend Developer (Python)\nExample Ltd\n"
    assert guess_title(text) == "Backend Developer (Python)"


def test_nothing_usable_gives_none():
    assert guess_title("Home\nJobs\n...\n12345\n") is None
    assert guess_title("x" * 200) is None
