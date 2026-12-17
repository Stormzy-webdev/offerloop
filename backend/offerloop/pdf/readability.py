"""Checks that the PDF reads correctly for a person and for an applicant tracking system (ATS).

An ATS copies the text out of the PDF. If the text can't be selected, comes
out garbled, or the links are dead images, the CV may be rejected before a
person ever sees it. These checks read the finished PDF back with pypdf,
the way an ATS would.
"""

from __future__ import annotations

import io
import re

from pydantic import BaseModel
from pypdf import PdfReader

from ..cv.contact import Contact
from .document import CVDocument

SECTION_TITLES = {"profile": "PROFILE", "skills": "TECHNICAL SKILLS", "experience": "PROFESSIONAL EXPERIENCE",
                  "projects": "PROJECTS", "education": "EDUCATION", "additional": "ADDITIONAL"}


class Readability(BaseModel):
    ok: bool
    problems: list[str] = []


def _squash(text: str) -> str:
    """Compare text ignoring spacing and case (PDF text extraction varies in both)."""
    return re.sub(r"\s+", "", text).lower()


# "No empty half page": the text on the last page should reach at least this
# far down it (0.5 = halfway). A CV that stops near the top of page 2 looks unfinished.
MIN_LAST_PAGE_FILL = 0.5


def last_page_fill(reader: PdfReader) -> float:
    """How far down the last page the text reaches: 0 = empty, 1 = to the bottom edge.

    pypdf reports each piece of text with two matrices: tm (position inside the
    text) and cm (the page's own transform, which Chromium uses to flip the
    y axis). Applying cm to tm's position gives the real point on the page,
    measured from the bottom, so the lowest text is the smallest y.
    """
    page = reader.pages[-1]
    height = float(page.mediabox.height)
    lowest = height

    def visit(text: str, cm: list[float], tm: list[float], _font: object, _size: object) -> None:
        nonlocal lowest
        if not text.strip():
            return
        x, y = tm[4], tm[5]
        page_y = cm[1] * x + cm[3] * y + cm[5]
        if 0 <= page_y <= height:
            lowest = min(lowest, page_y)

    page.extract_text(visitor_text=visit)
    return round((height - lowest) / height, 3)


def check(pdf: bytes, doc: CVDocument, max_pages: int = 2) -> Readability:
    reader = PdfReader(io.BytesIO(pdf))
    problems: list[str] = []
    if len(reader.pages) > max_pages:
        problems.append(f"The CV is {len(reader.pages)} pages; it should be at most {max_pages}.")
    fill = last_page_fill(reader)
    if len(reader.pages) > 1 and fill < MIN_LAST_PAGE_FILL:   # a one-page CV is as long as it needs to be
        problems.append(
            f"Page {len(reader.pages)} is only about {round(fill * 100)}% full. Accept more suggestions or add a "
            "bullet back to fill it, or shorten the CV to fit fewer pages."
        )

    text = "\n".join(page.extract_text() or "" for page in reader.pages)
    flat = _squash(text)
    if len(flat) < 200:
        problems.append("Almost no text could be copied out of the PDF; an ATS would see it as empty.")
    if "�" in text:
        problems.append("Some characters come out as unreadable symbols when copied.")

    contact: Contact = doc.contact
    for label, value in (("name", contact.name), ("email", contact.email), ("phone", contact.phone)):
        if value and _squash(value) not in flat:
            problems.append(f"Your {label} can't be found in the PDF's text.")

    present = {"profile": doc.profile, "skills": doc.skills, "experience": doc.experience,
               "projects": doc.projects, "education": doc.education, "additional": doc.additional}
    for key, title in SECTION_TITLES.items():
        if present[key] and _squash(title) not in flat:
            problems.append(f"The heading '{title}' can't be found in the PDF's text.")

    links = set()
    for page in reader.pages:
        for annot in page.get("/Annots") or []:
            action = annot.get_object().get("/A") or {}
            if action.get("/URI"):
                links.add(str(action["/URI"]))
    wanted = [v for v in (contact.email, contact.linkedin, contact.github, contact.portfolio) if v]
    for value in wanted:
        if not any(_squash(value.removeprefix("https://").removeprefix("http://")) in _squash(link) for link in links):
            problems.append(f"The link for {value} isn't clickable in the PDF.")
    return Readability(ok=not problems, problems=problems)
