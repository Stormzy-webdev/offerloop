"""The analysis reply: the ONE definition of what Claude must return.

Everything else is derived from these models:
- the JSON Schema passed to `claude -p --json-schema` (see `reply_json_schema`),
- the TypeScript types in frontend/src/api/types.gen.ts (scripts/gen_types.ps1),
- validation of every reply, including ones pasted in through ManualEngine.

Change a field here -> bump SCHEMA_VERSION -> regenerate the TypeScript types.
The version is part of the cache key, so old cached replies are not reused
with a different shape.

Note what is NOT here: the match score, the verdict and the posted date.
Code calculates those (scoring.py, freshness.py) so they are repeatable.
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

SCHEMA_VERSION = "3"


class _Strict(BaseModel):
    # Reject fields we didn't ask for, so a confused reply fails validation
    # instead of being quietly half-used.
    model_config = ConfigDict(extra="forbid")


class ExtractedJob(_Strict):
    """Details read from the advert. Empty string when the advert doesn't say."""

    company: str
    title: str
    location: str
    work_type: Literal["onsite", "hybrid", "remote", "unknown"]
    salary_text: str = Field(description="Salary exactly as written in the advert, or empty")
    date_posted_text: str = Field(description='Posting date phrase exactly as written, e.g. "3 days ago", or empty')
    closing_date_text: str = Field(description="Closing date exactly as written, or empty")
    contact_person: str = Field(description="Recruiter or contact named in the advert, or empty")
    source: Literal["linkedin", "pnet", "recruiter", "referral", "other", "unknown"]


class InjectionFlag(_Strict):
    """Text in the advert that tries to give instructions to an AI."""

    quote: str
    reason: str


class Requirement(_Strict):
    id: str = Field(description='Short id, "r1", "r2", ...')
    text: str = Field(description="The requirement, in the advert's own words, shortened")
    # "duty": something the job holder will do (from the duties list), mapped to evidence like a requirement.
    # Duties are listed and checked but not scored: scoring.toml has no weight for them.
    category: Literal["must", "nice", "experience", "location_eligibility", "duty"]
    status: Literal["met", "partial", "missing"]
    evidence_fact_ids: list[str] = Field(description="Fact keys that show the requirement is met; empty if missing")
    evidence_note: str = Field(description="One short sentence on why this status")
    dealbreaker: bool = Field(description="True only for a hard requirement the candidate clearly cannot meet")
    gap_type: Literal["cv_hides_it", "real_gap", "none"] = Field(
        description="cv_hides_it: facts show it but the usual CV wording doesn't make it obvious. "
        "real_gap: nothing in the facts. none: met and visible."
    )
    suggested_fix: str = Field(description="For cv_hides_it: the change that makes it visible. Otherwise empty")
    # Default "" so analyses saved before this field existed still load.
    honest_answer: str = Field(
        default="",
        description="For real_gap and partial: one honest first-person sentence for a cover note or interview, "
        "built only from facts (a related skill, an equivalent such as a bootcamp plus shipped projects). Otherwise empty",
    )


class AskUser(_Strict):
    """Something the candidate probably has that isn't in the facts."""

    question: str = Field(description='A yes/no question, e.g. "Have you used Docker in a project?"')
    why: str


class TailoredLine(_Strict):
    fact_ids: list[str] = Field(min_length=1, description="Every fact key this line is built from")
    text: str
    change_type: Literal["unchanged", "reworded", "shortened", "reordered"]
    reason: str = Field(description="Why this line or change helps for this job; empty if unchanged")


class TailoredSection(_Strict):
    name: Literal["profile", "skills", "experience", "projects", "education", "additional"]
    items: list[TailoredLine]


class TailoredCV(_Strict):
    headline: str = Field(description="One-line headline under the name; built only from facts")
    headline_fact_ids: list[str]
    sections: list[TailoredSection]


class BestProject(_Strict):
    fact_id: str = Field(description="Key of a project fact")
    why: str = Field(description="One sentence on why it proves the candidate can do this job")
    pitch: str = Field(description="About 30 seconds spoken (70-90 words), first person, facts only")


class Outreach(_Strict):
    """Shown from Phase 2; returned now so cached replies stay complete."""

    contact_type: str = Field(description="Who to message, e.g. the recruiter named in the advert")
    linkedin_search: str = Field(description="What to type into LinkedIn search to find them")
    note_draft: str = Field(description="Under 80 words; mentions the role and one relevant project")


class AnalysisReply(_Strict):
    job: ExtractedJob
    injection_flags: list[InjectionFlag]
    requirements: list[Requirement]
    top_strength: str = Field(description="Short phrase, e.g. 'strong React and API match'")
    top_gap: str = Field(description="Short phrase, e.g. 'no Docker experience shown'; empty if none")
    ask_user: list[AskUser]
    tailored_cv: TailoredCV
    relevance_order: list[str] = Field(
        description="Fact keys of bullets and projects in the tailored CV, most relevant first. Used to cut to 2 pages."
    )
    # Default "" so analyses saved before this field existed still load.
    cover_note: str = Field(
        default="",
        description="A short cover note for the application, under 150 words, first person, facts only: names the role, "
        "the two strongest matches, and one honest sentence on the top gap",
    )
    best_projects: list[BestProject] = Field(max_length=2)
    project_order: list[str] = Field(description="Project fact keys in the order they should appear")
    outreach: Outreach


def reply_json_schema() -> dict:
    """JSON Schema for the reply, for `claude --json-schema` and for TypeScript generation.

    Pydantic gives every field a "title" ("Company", "Title", ...). Those add
    nothing for Claude and become dozens of pointless type aliases in the
    generated TypeScript, so field titles are removed. Model titles (the
    names under $defs) stay, so the TypeScript interfaces keep good names.
    """
    schema = AnalysisReply.model_json_schema()
    for model in [schema, *schema.get("$defs", {}).values()]:
        for prop in model.get("properties", {}).values():
            prop.pop("title", None)
            if "items" in prop:
                prop["items"].pop("title", None)
    return schema
