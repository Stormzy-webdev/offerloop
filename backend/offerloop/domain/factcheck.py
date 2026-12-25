"""The fact check: does a tailored CV line only claim what its facts say?

Every tailored line lists the fact keys it was built from. This module
checks, with plain string matching (no AI, no language understanding):

1. Every key exists in the master CV version the analysis used.
2. Every NUMBER, known TERM (technology, employer, job title, institution,
   project name), other NAME (a capitalised word that doesn't start a
   sentence, e.g. an employer we've never heard of) and MONTH-YEAR date in
   the line also appears in the
   "evidence": the text of those facts plus their parents (a bullet inherits
   its job's employer, title and dates; a project its stack and link).
   Anything missing BLOCKS the line, with the reason.
3. Banned words (config/banned_words.txt) only FLAG the line.

Known terms come from the facts themselves plus config/tech_terms.txt, a
general vocabulary, so a technology the candidate has never used is still
recognised as a claim. config/term_aliases.toml makes "JS" = "JavaScript".

Matching rules, chosen to keep false blocks rare:
- In the LINE, a one-word, letters-only name is matched with its exact
  capitalisation ("Express" the framework, not "express" the verb; "Go",
  not "go"). Anything with a digit, symbol or space ("Node.js", "C#",
  "REST APIs") is matched in any case. In the EVIDENCE, matching ignores
  case, which only makes the check more forgiving.
- Longer names are matched first and their text is then set aside, so
  "React Native" isn't also counted as "React".
- A trailing "s" is optional ("REST API" matches "REST APIs").
- Numbers glued to letters ("3D", "HTML5", "ES6") aren't treated as numbers.
  Number words one to twenty count as digits ("six" = 6).

What it CANNOT catch (see the Phase 1 plan): invented claims in plain words
("mentored junior developers"), a changed role with the right words ("led a
team of 6" when you were one of the 6), inflated verbs, soft skills, two
true facts combined into a false one, and technologies missing from the
vocabulary. That's why each changed line shows its source facts on screen.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from functools import cache

from pydantic import BaseModel

from ..config import banned_words, common_capitals, tech_terms, term_aliases
from ..cv.facts import Fact, FactSet

_NUMBER_WORDS = {
    "one": "1", "two": "2", "three": "3", "four": "4", "five": "5", "six": "6", "seven": "7", "eight": "8",
    "nine": "9", "ten": "10", "eleven": "11", "twelve": "12", "thirteen": "13", "fourteen": "14",
    "fifteen": "15", "sixteen": "16", "seventeen": "17", "eighteen": "18", "nineteen": "19", "twenty": "20",
}
# A number not glued to letters on either side: "6", "6+", "300,000", "4.62", but not "3D" or "HTML5".
_NUMBER = re.compile(r"(?<![A-Za-z0-9.,])(\d{1,3}(?:,\d{3})+|\d+(?:\.\d+)?)(?![A-Za-z0-9])")
_NUMBER_WORD = re.compile(r"\b(" + "|".join(_NUMBER_WORDS) + r")\b", re.IGNORECASE)
_MONTHS = ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"]
_MONTH_YEAR = re.compile(
    r"\b(jan|feb|mar|apr|may|jun|jul|aug|sep|sept|oct|nov|dec)[a-z]*\.?\s+(\d{4})\b", re.IGNORECASE
)


class SourceHint(BaseModel):
    """Another approved fact that contains something a blocked line is missing."""
    key: str
    label: str           # a readable name for the fact, for the screen
    covers: list[str]    # which missing items it contains


class LineCheck(BaseModel):
    ok: bool                  # False = blocked
    problems: list[str] = []  # why it's blocked
    flags: list[str] = []     # warnings that don't block (banned words)
    # When a missing item is true elsewhere in the facts, the line usually just
    # cited the wrong fact. These are offered as "Add source"; never added automatically,
    # because two true facts joined in one sentence can still make a false claim.
    found_in: list[SourceHint] = []


# ---- Building the vocabulary -----------------------------------------------

def config_names() -> dict[str, str]:
    """Each known technology as it should be written on screen, by the lowercase name find_terms returns."""
    names: dict[str, str] = {}
    for _, canonical in _config_vocabulary():
        names.setdefault(canonical.lower(), canonical)
    return names


def _split_name(item: str) -> list[str]:
    """Break a skill or name into checkable parts.

    "Unity (C#)" -> ["Unity", "C#"]; "Three.js / React Three Fiber" -> both;
    "Recipe Box – Meal Planning Assistant" -> both halves.
    """
    parts = [item]
    inner = re.findall(r"\(([^)]*)\)", item)
    if inner:
        parts = [re.sub(r"\([^)]*\)", "", item)] + inner
    pieces: list[str] = []
    for part in parts:
        pieces.extend(re.split(r"\s+[/–—-]\s+|,", part))
    return [p.strip() for p in pieces if len(p.strip()) >= 2 or p.strip() in ("C", "R")]


def _is_term(name: str) -> bool:
    """Only names that look like proper nouns or tech are checked.

    Lowercase phrases from the skills list ("responsive design", "data
    modelling") are ordinary words a line may rephrase freely.
    """
    return any(ch.isupper() or ch.isdigit() or ch in "#+./" for ch in name)


def _fact_terms(fact: Fact) -> list[str]:
    names: list[str] = [*fact.items, *fact.stack]
    names += [fact.employer, fact.institution, fact.name]
    if fact.kind in ("job", "education"):
        names.append(fact.title)
    terms = []
    for name in names:
        if name:
            terms.extend(p for p in _split_name(name) if _is_term(p))
    return terms


@dataclass
class _Vocabulary:
    canonical: dict[str, str] = field(default_factory=dict)   # lowercase spelling -> canonical lowercase
    spellings: list[str] = field(default_factory=list)        # every spelling, longest first

    def add(self, spelling: str, canonical: str) -> None:
        key = spelling.lower()
        if key not in self.canonical:
            self.canonical[key] = canonical.lower()
            self.spellings.append(spelling)


@cache
def _config_vocabulary() -> tuple[tuple[str, str], ...]:
    # Aliases come first: the first registration of a spelling wins, so "MCP"
    # must join "Model Context Protocol (MCP)" before tech_terms.txt adds it alone.
    pairs: list[tuple[str, str]] = []
    for canonical, aliases in term_aliases().items():
        pairs.append((canonical, canonical))
        pairs.extend((alias, canonical) for alias in aliases)
    pairs += [(term, term) for term in tech_terms()]
    return tuple(pairs)


def build_vocabulary(facts: FactSet) -> _Vocabulary:
    vocab = _Vocabulary()
    alias_of = {spelling.lower(): canonical for spelling, canonical in _config_vocabulary()}
    for spelling, canonical in _config_vocabulary():
        vocab.add(spelling, canonical)
    for fact in facts.facts:
        for term in _fact_terms(fact):
            # A fact term that is a known alias joins that alias's group.
            vocab.add(term, alias_of.get(term.lower(), term))
    vocab.spellings.sort(key=len, reverse=True)
    return vocab


@cache
def _pattern(spelling: str, exact_case: bool) -> re.Pattern[str]:
    body = r"\s+".join(re.escape(word) for word in spelling.split())
    flags = 0 if exact_case else re.IGNORECASE
    return re.compile(rf"(?<![A-Za-z0-9]){body}s?(?![A-Za-z0-9])", flags)


def find_terms(text: str, vocab: _Vocabulary, in_line: bool) -> tuple[set[str], str]:
    """Canonical names of every known term in the text, longest match first.

    Also returns the text with those terms blanked out, for the name check.
    """
    found: set[str] = set()
    for spelling in vocab.spellings:
        exact = in_line and spelling.isalpha() and " " not in spelling
        pattern = _pattern(spelling, exact)
        if pattern.search(text):
            found.add(vocab.canonical[spelling.lower()])
            text = pattern.sub(lambda m: " " * len(m.group(0)), text)  # set the match aside
    return found, text


# A run of capitalised words: "Coastal Bank", "Harbour Museum", "GDPR".
_NAME_RUN = re.compile(r"(?<![\w'.])[A-Z][\w'&.+-]*(?:\s+[A-Z][\w'&.+-]*)*")
_SENTENCE_START = re.compile(r"(^|[.!?:;(]\s*|\n\s*|[•·-]\s+)$")


def find_names(text: str) -> list[str]:
    """Capitalised word runs that aren't just the first word of a sentence.

    A sentence's first word is capitalised anyway ("Built ..."), so it's
    skipped; if more capitalised words follow it ("Coastal Bank ..." at the
    start), the rest of the run is still checked. "I" is never a name.
    """
    names = []
    for match in _NAME_RUN.finditer(text):
        words = match.group(0).split()
        if _SENTENCE_START.search(text[: match.start()]):
            words = words[1:]
        # "I" and its short forms (I'm, I've, I'd, I'll) are never names; they turn up in messages.
        words = [w.rstrip(".") for w in words if w.rstrip(".") not in ("I", "", "I'm", "I've", "I'd", "I'll")]
        if words:
            names.append(" ".join(words))
    return names


# "one" is often a pronoun, not a count: "each one", "every one", "the one that", "one of the".
_ONE_BEFORE = re.compile(r"\b(each|every|any|no|the|this|that|which|another|someone|anyone|everyone)\s+$", re.IGNORECASE)
_ONE_AFTER = re.compile(r"^\s+(of|another)\b", re.IGNORECASE)


def _pronoun_one(text: str, match: re.Match[str]) -> bool:
    if match.group(1).lower() != "one":
        return False
    return bool(_ONE_BEFORE.search(text[: match.start()]) or _ONE_AFTER.match(text[match.end():]))


# A number word inside a product name isn't a count: "Three.js", "React Three Fiber".
_NAME_BEFORE = re.compile(r"\b[A-Z][\w#+]*\s+$")


def _in_a_name(text: str, match: re.Match[str]) -> bool:
    if re.match(r"\.[A-Za-z]", text[match.end():]):
        return True   # "Three.js"
    # A capitalised number word right after another capitalised word, mid-sentence: "React Three Fiber".
    # "...Hub. Three years" doesn't count, because the word before ends the sentence.
    return match.group(1)[0].isupper() and bool(_NAME_BEFORE.search(text[: match.start()]))


def find_numbers(text: str) -> set[str]:
    numbers = {m.group(1).replace(",", "") for m in _NUMBER.finditer(text)}
    numbers |= {_NUMBER_WORDS[m.group(1).lower()] for m in _NUMBER_WORD.finditer(text)
                if not _pronoun_one(text, m) and not _in_a_name(text, m)}
    return numbers


def find_month_years(text: str) -> set[str]:
    return {f"{m.group(1).lower()[:3]} {m.group(2)}" for m in _MONTH_YEAR.finditer(text)}


# ---- Evidence ----------------------------------------------------------------

def fact_text(fact: Fact) -> str:
    parts = [fact.text, fact.label, fact.title, fact.employer, fact.institution, fact.name,
             fact.link, fact.note, fact.start, fact.end, *fact.items, *fact.stack]
    return " | ".join(p for p in parts if p)


def fact_label(fact: Fact, facts: dict[str, Fact]) -> str:
    """A short human name for a fact: "Recipe Box", "Skills: Backend", "Lantern Logistics: Built a React…"."""
    def short(text: str) -> str:
        return text if len(text) <= 60 else text[:57].rstrip() + "…"

    if fact.kind == "bullet":
        parent = facts.get(fact.parent or "")
        owner = (parent.name or parent.employer or parent.title) if parent else ""
        return f"{owner}: {short(fact.text)}" if owner else short(fact.text)
    if fact.kind == "skill":
        return f"Skills: {fact.label}"
    if fact.kind == "profile":
        return "Profile"
    if fact.name:
        return fact.name
    if fact.employer:
        return f"{fact.title} at {fact.employer}"
    if fact.institution:
        return f"{fact.title}, {fact.institution}"
    if fact.label == "Confirmed" and fact.text:   # an answered question: the label says nothing, the answer does
        return f"Your answer: {short(fact.text)}"
    return fact.title or fact.label or short(fact.text) or fact.key


def evidence_text(keys: list[str], facts: dict[str, Fact], with_children: bool = False) -> str:
    """Text of the given facts, their parents (and optionally their children)."""
    chosen: dict[str, Fact] = {}
    for key in keys:
        fact = facts.get(key)
        while fact is not None and fact.key not in chosen:
            chosen[fact.key] = fact
            fact = facts.get(fact.parent or "")
    if with_children:
        grew = True
        while grew:
            grew = False
            for fact in facts.values():
                if fact.parent in chosen and fact.key not in chosen:
                    chosen[fact.key] = fact
                    grew = True
    return "\n".join(fact_text(f) for f in chosen.values())


# ---- The check ---------------------------------------------------------------

class FactChecker:
    """Checks lines against one master CV version (approved facts only)."""

    def __init__(self, facts: FactSet):
        self.facts = facts.approved().by_key()
        self.vocab = build_vocabulary(facts.approved())

    def check(self, text: str, fact_ids: list[str], with_children: bool = False, names_from: str = "",
              free_label: bool = False) -> LineCheck:
        """Check one line against the facts it cites.

        names_from: other text whose names are allowed too (the advert, for a
        message to the recruiter: their name and the company's). Only names:
        technologies, numbers and dates must still come from your facts.

        free_label: for a skills line like "Tools & Cloud: Git, Vite". The group heading
        before the first colon is a label, not a claim, so its words aren't name-checked.
        Technologies, numbers and dates in the heading are still checked.
        """
        problems: list[str] = []
        if not fact_ids:
            problems.append("This line doesn't say which facts it came from.")
        unknown = [k for k in fact_ids if k not in self.facts]
        problems += [f"Unknown fact: {k}" for k in unknown]

        evidence = evidence_text([k for k in fact_ids if k in self.facts], self.facts, with_children)
        # A profile or skills line can cite most of the Master CV. Listing every id
        # buried the actual problem, so a long list becomes a count.
        if len(fact_ids) > 4:
            sources = f"{len(fact_ids)} facts"
        else:
            sources = ", ".join(fact_ids) or "no facts"

        line_terms, rest_of_line = find_terms(text, self.vocab, in_line=True)
        if free_label and ":" in rest_of_line:
            # rest_of_line has the same length as text (terms are blanked, not removed).
            colon = rest_of_line.index(":")
            rest_of_line = " " * colon + rest_of_line[colon:]
        names = [n for n in find_names(rest_of_line) if n.lower() not in common_capitals()]
        if names_from:
            allowed = names_from.lower()
            names = [n for n in names if not all(w.lower() in allowed for w in n.split())]
        missing = self._missing(evidence, line_terms, names, find_numbers(text), find_month_years(text))
        for kind, item in missing:
            problems.append(f"{self._describe(kind, item)} isn't in the facts this line uses ({sources}).")

        flags = [f"Uses the banned word '{word}'." for word in banned_words()
                 if re.search(rf"(?<![A-Za-z]){re.escape(word)}(?![A-Za-z])", text, re.IGNORECASE)]
        hints = self._source_hints(missing, fact_ids, line_terms, names, text) if missing else []
        return LineCheck(ok=not problems, problems=problems, flags=flags, found_in=hints)

    def _missing(self, evidence: str, terms: set[str], names: list[str], numbers: set[str],
                 dates: set[str]) -> list[tuple[str, str]]:
        """Everything the line claims that the evidence doesn't contain, as (kind, item) pairs."""
        evidence_terms, _ = find_terms(evidence, self.vocab, in_line=False)
        evidence_lower = evidence.lower()
        missing = [("term", t) for t in sorted(terms - evidence_terms)]
        # Names the vocabulary doesn't know: every word must appear in the evidence.
        missing += [("name", n) for n in names
                    if any(not re.search(rf"(?<![a-z0-9]){re.escape(w.lower())}s?(?![a-z0-9])", evidence_lower)
                           for w in n.split())]
        missing += [("number", n) for n in sorted(numbers - find_numbers(evidence), key=float)]
        missing += [("date", d) for d in sorted(dates - find_month_years(evidence))]
        return missing

    def _describe(self, kind: str, item: str) -> str:
        if kind == "term":
            return f"'{self._display(item)}'"
        if kind == "number":
            return f"The number {item}"
        if kind == "date":
            return f"The date {item.title()}"
        return f"'{item}'"

    def _source_hints(self, missing: list[tuple[str, str]], fact_ids: list[str], terms: set[str],
                      names: list[str], text: str) -> list[SourceHint]:
        """Other facts that would supply some of the missing items, best first (at most 3).

        Only named things (technologies, projects, employers) count: a number or
        date showing up in some unrelated fact is a coincidence, not a source.
        """
        missing = [(kind, item) for kind, item in missing if kind in ("term", "name")]
        if not missing:
            return []
        hints = []
        for key, fact in self.facts.items():
            if key in fact_ids:
                continue
            still_missing = self._missing(evidence_text([key], self.facts), terms, names,
                                          find_numbers(text), find_month_years(text))
            covers = [self._describe(kind, item).strip("'") for kind, item in missing
                      if (kind, item) not in still_missing]
            if covers:
                hints.append(SourceHint(key=key, label=fact_label(fact, self.facts), covers=covers))
        hints.sort(key=lambda hint: len(hint.covers), reverse=True)
        return hints[:3]

    def _display(self, canonical: str) -> str:
        """The nicest spelling of a canonical term, for messages."""
        for spelling in self.vocab.spellings:
            if spelling.lower() == canonical:
                return spelling
        return canonical
