import pytest
from pydantic import ValidationError

from offerloop.ai.export_schema import SCHEMA_FILE, schema_file_text
from offerloop.ai.schema import AnalysisReply


def valid_reply() -> dict:
    """A minimal reply that should pass validation."""
    return {
        "job": {
            "company": "Acme", "title": "Junior Developer", "location": "Durban", "work_type": "hybrid",
            "salary_text": "", "date_posted_text": "2 days ago", "closing_date_text": "",
            "contact_person": "", "source": "linkedin",
        },
        "injection_flags": [],
        "requirements": [{
            "id": "r1", "text": "React", "category": "must", "status": "met",
            "evidence_fact_ids": ["job.lantern.b1"], "evidence_note": "Built a React dashboard.",
            "dealbreaker": False, "gap_type": "none", "suggested_fix": "",
        }],
        "top_strength": "React match",
        "top_gap": "",
        "ask_user": [],
        "tailored_cv": {
            "headline": "Junior Developer – React and Python",
            "headline_fact_ids": ["profile"],
            "sections": [{"name": "experience", "items": [{
                "fact_ids": ["job.lantern.b1"], "text": "Built a React dashboard.",
                "change_type": "shortened", "reason": "React is a must-have.",
            }]}],
        },
        "relevance_order": ["job.lantern.b1"],
        "best_projects": [{"fact_id": "proj.recipes", "why": "Shows React.", "pitch": "I built..."}],
        "project_order": ["proj.recipes"],
        "outreach": {"contact_type": "Recruiter", "linkedin_search": "Acme recruiter", "note_draft": "Hi..."},
    }


def test_valid_reply_passes():
    AnalysisReply.model_validate(valid_reply())


def test_unknown_enum_value_fails():
    reply = valid_reply()
    reply["requirements"][0]["status"] = "probably"
    with pytest.raises(ValidationError):
        AnalysisReply.model_validate(reply)


def test_extra_fields_fail():
    reply = valid_reply()
    reply["match_score"] = 87  # Claude must not score; code does
    with pytest.raises(ValidationError):
        AnalysisReply.model_validate(reply)


def test_tailored_line_needs_a_fact_id():
    reply = valid_reply()
    reply["tailored_cv"]["sections"][0]["items"][0]["fact_ids"] = []
    with pytest.raises(ValidationError):
        AnalysisReply.model_validate(reply)


def test_at_most_two_best_projects():
    reply = valid_reply()
    reply["best_projects"] = reply["best_projects"] * 3
    with pytest.raises(ValidationError):
        AnalysisReply.model_validate(reply)


def test_frontend_schema_file_is_up_to_date():
    # If this fails: run scripts\gen_types.ps1 and commit the result.
    assert SCHEMA_FILE.read_text(encoding="utf-8") == schema_file_text()
