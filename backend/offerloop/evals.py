"""Scoring Claude's tailoring on a set of adverts, so a prompt change can be judged on numbers.

`scripts/eval_prompt.py` runs the adverts through the real engine and uses these helpers. The helpers
only read a finished job view (the same JSON the Job screen gets), so they are tested without Claude.
"""

from __future__ import annotations

import json
from pathlib import Path

from pydantic import BaseModel


DEFAULT_PERSON = "harborlight_cv.json"


def person_facts(advert: Path) -> list[dict]:
    """The invented person's Master CV to use for one advert.

    people.json (next to the adverts) lists the adverts that use someone other than the default person.
    """
    people = json.loads((advert.parent / "people.json").read_text(encoding="utf-8"))
    cv = advert.parent.parent / people.get(advert.stem, DEFAULT_PERSON)
    return json.loads(cv.read_text(encoding="utf-8"))["facts"]


def accept_suggestions(client, job_id: int) -> dict:
    """Accept every suggestion that passed the fact check, then return the job view (`client` talks to the app).

    Without this the view describes your original wording, with no headline, not what Claude wrote,
    so every run would report a broken headline rule.
    """
    tailored = client.get(f"/api/jobs/{job_id}").json()["tailored"]
    client.post(f"/api/tailored/{tailored['id']}/accept-all").raise_for_status()   # or the report would score the wrong wording
    # Refused (and left as it is) if the headline failed the fact check.
    headline = client.patch(f"/api/tailored/{tailored['id']}/headline", json={"action": "accept"})
    if headline.status_code != 409:
        headline.raise_for_status()
    return client.get(f"/api/jobs/{job_id}").json()


class EvalRow(BaseModel):
    advert: str
    calls: int                 # Claude calls used (2 means the one retry was needed)
    seconds: int
    hard_failures: int         # CV rules still broken after repair and retry (checklist items marked "fix")
    blocked_lines: int         # lines the fact check blocked
    profile_words: int
    left_out: int              # facts from the Master CV that this CV doesn't use
    problems: list[str] = []   # the plain-language text of what is still broken


class EvalReport(BaseModel):
    prompt_version: str
    model: str
    made_on: str
    rows: list[EvalRow]


def score_view(advert: str, view: dict, calls: int, seconds: float) -> EvalRow:
    """Turn one finished job view into a row of numbers."""
    checklist = view.get("checklist") or []
    broken = [item["detail"] for item in checklist if item["severity"] == "fix" and not item["passed"]]
    lines = (view.get("tailored") or {}).get("lines") or []
    profile = next((ln for ln in lines if ln.get("section") == "profile"), None)
    text = (profile.get("text") or "") if profile else ""
    return EvalRow(
        advert=advert, calls=calls, seconds=round(seconds), hard_failures=len(broken),
        blocked_lines=sum(1 for ln in lines if not ln["check"]["ok"]),
        profile_words=len(text.split()), left_out=len(view.get("left_out") or []), problems=broken,
    )


COLUMNS = [("calls", "Calls"), ("seconds", "Seconds"), ("hard_failures", "Rules broken"),
           ("blocked_lines", "Blocked lines"), ("profile_words", "Profile words"), ("left_out", "Left out")]


def render_markdown(report: EvalReport) -> str:
    head = "| Advert | " + " | ".join(label for _, label in COLUMNS) + " |"
    rule = "|---|" + "---|" * len(COLUMNS)
    rows = ["| " + row.advert + " | " + " | ".join(str(getattr(row, key)) for key, _ in COLUMNS) + " |" for row in report.rows]
    total_calls = sum(r.calls for r in report.rows)
    lines = [f"# Prompt v{report.prompt_version} on {report.model}, {report.made_on}", "", head, rule, *rows, "",
             f"{len(report.rows)} adverts, {total_calls} Claude calls, "
             f"{sum(1 for r in report.rows if r.calls > 1)} needed the retry, "
             f"{sum(r.hard_failures for r in report.rows)} rules still broken in total."]
    for row in report.rows:
        for problem in row.problems:
            lines.append(f"- {row.advert}: {problem}")
    return "\n".join(lines) + "\n"


# For the numbers where lower is better, a drop is "better".
_LOWER_IS_BETTER = {"calls", "seconds", "hard_failures", "blocked_lines", "left_out"}


def compare(old: EvalReport, new: EvalReport) -> str:
    """Two reports side by side: every number with how it moved. Matches adverts by name."""
    old_rows = {r.advert: r for r in old.rows}
    out = [f"# Prompt v{old.prompt_version} ({old.model}) against v{new.prompt_version} ({new.model})", ""]
    better = worse = 0
    for row in new.rows:
        before = old_rows.get(row.advert)
        if before is None:
            out.append(f"- {row.advert}: not in the older report")
            continue
        parts = []
        for key, label in COLUMNS:
            a, b = getattr(before, key), getattr(row, key)
            if key == "seconds":   # timing wobbles from run to run, so it is shown but not judged
                parts.append(f"{label} {a} -> {b}")
                continue
            verdict = "same"
            if a != b and key in _LOWER_IS_BETTER:
                verdict = "better" if b < a else "worse"
                better += verdict == "better"
                worse += verdict == "worse"
            parts.append(f"{label} {a} -> {b}" + ("" if verdict == "same" else f" ({verdict})"))
        out.append(f"- {row.advert}: " + ", ".join(parts))
    out += ["", f"Overall: {better} numbers better, {worse} worse."]
    return "\n".join(out) + "\n"


def save_report(report: EvalReport, folder: Path) -> Path:
    folder.mkdir(parents=True, exist_ok=True)
    stem = f"{report.made_on}-prompt-v{report.prompt_version}"
    (folder / f"{stem}.md").write_text(render_markdown(report), encoding="utf-8")
    target = folder / f"{stem}.json"
    target.write_text(report.model_dump_json(indent=2), encoding="utf-8")
    return target


def load_report(path: Path) -> EvalReport:
    return EvalReport.model_validate(json.loads(path.read_text(encoding="utf-8")))
