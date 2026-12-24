"""Turn a CVDocument into a PDF: HTML from the template, printed by installed Edge.

Playwright drives Microsoft Edge (channel="msedge"), which every Windows PC
has, so no browser is downloaded. Edge is only a hidden printer here; the
user can browse with anything.

If the CV runs past two pages, the least relevant bullets are left out one
at a time (Claude's relevance_order, least relevant last) until it fits.
Everything left out is reported back, so nothing disappears silently.
"""

from __future__ import annotations

import base64
import html
import io
import re
from collections.abc import Callable
from dataclasses import dataclass, field
from functools import cache
from pathlib import Path

from jinja2 import Environment, FileSystemLoader, select_autoescape
from pypdf import PdfReader

from ..paths import PROJECT_ROOT
from .document import CVDocument, Entry

TEMPLATES = Path(__file__).parent / "templates"
LATO = PROJECT_ROOT / "frontend" / "public" / "fonts" / "lato"
MAX_PAGES = 2

_env = Environment(loader=FileSystemLoader(TEMPLATES), autoescape=select_autoescape(["html", "j2"]))


class PdfError(Exception):
    """Something stopped the PDF from being made; the message is for the user."""


@cache
def _font_css() -> str:
    """Lato embedded in the page, so the PDF never depends on installed fonts."""
    faces = [("Lato-Regular.ttf", 400, "normal"), ("Lato-Bold.ttf", 700, "normal"),
             ("Lato-Italic.ttf", 400, "italic"), ("Lato-BoldItalic.ttf", 700, "italic")]
    rules = []
    for file, weight, style in faces:
        data = base64.b64encode((LATO / file).read_bytes()).decode("ascii")
        rules.append(f'@font-face {{ font-family: "Lato"; src: url(data:font/ttf;base64,{data}) format("truetype");'
                     f" font-weight: {weight}; font-style: {style}; }}")
    return "\n".join(rules)


def _contact_rows(doc: CVDocument) -> list[list[dict]]:
    c = doc.contact
    def item(text: str, href: str = "") -> dict:
        return {"text": text, "href": href}
    def web(link: str) -> dict:
        shown = link.removeprefix("https://").removeprefix("http://").removeprefix("www.").rstrip("/")
        return item(shown, link if link.startswith("http") else f"https://{link}")
    first = [item(c.phone, "tel:" + "".join(ch for ch in c.phone if ch.isdigit() or ch == "+")) if c.phone else None,
             item(c.email, f"mailto:{c.email}") if c.email else None,
             item(c.location) if c.location else None]
    second = [web(c.linkedin) if c.linkedin else None, web(c.github) if c.github else None,
              web(c.portfolio) if c.portfolio else None]
    return [row for row in ([i for i in first if i], [i for i in second if i]) if row]


def to_html(doc: CVDocument) -> str:
    return _env.get_template("cv.html.j2").render(doc=doc, contact_rows=_contact_rows(doc), fonts=_font_css())


def print_pdf(page_html: str) -> bytes:
    """Print HTML to PDF with installed Edge."""
    from playwright.sync_api import Error as PlaywrightError
    from playwright.sync_api import sync_playwright

    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(channel="msedge")
            try:
                page = browser.new_page()
                page.set_content(page_html, wait_until="load")
                page.evaluate("document.fonts.ready")
                # margins come from the template's @page rule
                return page.pdf(format="A4", print_background=True, prefer_css_page_size=True, tagged=True)
            finally:
                browser.close()
    except PlaywrightError as error:
        if "msedge" in str(error) or "Executable" in str(error):
            raise PdfError("Microsoft Edge wasn't found. Offerloop uses it in the background to print the PDF.")
        raise PdfError(f"The PDF couldn't be printed: {error.message if hasattr(error, 'message') else error}")


def page_count(pdf: bytes) -> int:
    return len(PdfReader(io.BytesIO(pdf)).pages)


@dataclass
class Rendered:
    pdf: bytes
    html: str
    pages: int
    cut: list[str] = field(default_factory=list)   # texts left out to fit two pages


def _cuttable(doc: CVDocument) -> list[tuple[Entry, object, str]]:
    """Every experience/project bullet (and sub-bullet) that may be left out: (entry, holder list, fact key)."""
    found = []
    for entry in doc.experience + doc.projects:
        for bullet in entry.bullets:
            found.append((entry, entry.bullets, bullet))
            for child in bullet.children:
                found.append((entry, bullet.children, child))
    return found


@dataclass
class TrimRules:
    """What may be cut to fit the page limit (your own order comes from private/cv_rules.toml)."""
    never_trim: tuple[str, ...] = ()     # entry keys whose bullets are never cut
    trim_first: tuple[str, ...] = ()     # entry keys whose bullets go first
    build_starts: tuple[str, ...] = ()   # words that mark a coding bullet: a role's are never cut
    # Says whether a bullet's text shares a skill or topic with the advert (domain/advert_match.py).
    # Bullets that do are cut after the ones that don't.
    matches: Callable[[str], bool] | None = None


def _shows_build(text: str, starts: tuple[str, ...]) -> bool:
    lowered = " " + text.lower()
    return any(re.search(rf"(?<![a-z]){re.escape(s)}", lowered) for s in starts)


def _least_relevant(doc: CVDocument, relevance: list[str], rules: TrimRules = TrimRules(),
                    relax_never_trim: bool = False):
    """The bullet to cut next, or None if nothing may be cut.

    Never cut: the last bullet of any job or project (no empty headings), bullets of projects
    in never_trim, or a job's coding bullets (every role must show something you built).
    Never cut a bullet you pinned (not even as a last resort).
    Cut first: bullets that share nothing with the advert (see TrimRules.matches), and within those
    the projects in trim_first. Then the least relevant by Claude's order; unranked bullets go first,
    from the bottom.

    relax_never_trim: last resort, used only when nothing else can be cut and the CV is still
    over the page limit. A 3-page CV is worse than a never-trim project losing a bullet, so
    those bullets become cuttable (the other rules still hold).
    """
    rank = {key: i for i, key in enumerate(relevance)}
    candidates = []
    for entry, holder, bullet in _cuttable(doc):
        if holder is entry.bullets and len(entry.bullets) == 1:
            continue
        if bullet.pinned:
            continue
        if entry.key in rules.never_trim and not relax_never_trim:
            continue
        if entry in doc.experience and _shows_build(bullet.text, rules.build_starts):
            continue
        candidates.append((entry, holder, bullet))
    if not candidates:
        return None
    position = {id(c[2]): i for i, c in enumerate(candidates)}
    matches = rules.matches or (lambda _text: False)
    return max(candidates, key=lambda c: (not matches(c[2].text), c[0].key in rules.trim_first,
                                          rank.get(c[2].fact_key, len(rank) + 1), position[id(c[2])]))


def render(doc: CVDocument, relevance: list[str], max_pages: int = MAX_PAGES, max_rounds: int = 40,
           rules: TrimRules = TrimRules()) -> Rendered:
    """Render, cutting the least relevant bullets until the CV fits on max_pages pages (two by default)."""
    cut: list[str] = []
    for _ in range(max_rounds):
        page_html = to_html(doc)
        pdf = print_pdf(page_html)
        pages = page_count(pdf)
        if pages <= max_pages:
            return Rendered(pdf=pdf, html=page_html, pages=pages, cut=cut)
        choice = _least_relevant(doc, relevance, rules) or _least_relevant(doc, relevance, rules, relax_never_trim=True)
        if choice is None:
            break
        entry, holder, bullet = choice
        holder.remove(bullet)
        cut.append(bullet.text)
        if entry in doc.projects and not entry.bullets:
            doc.projects.remove(entry)  # a project with nothing left to say is left out whole
            cut.append(f"(project) {html.unescape(entry.heading)}")
    return Rendered(pdf=pdf, html=page_html, pages=pages, cut=cut)
