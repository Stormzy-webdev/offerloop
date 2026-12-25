"""Fail if the built demo (frontend/dist-demo) could hold anything private. The last step of `npm run build:demo`.

    backend\\.venv\\Scripts\\python -X utf8 scripts\\check_demo_build.py frontend\\dist-demo

It fails on:
  - a path with "private" in it, a file over 10 MB, a kind of file a web page doesn't need, or a PDF outside demo/pdf/
  - "127.0.0.1", "/api" or "offerloop.db" (the demo must not know about the real app)
  - any term from private/leak_terms.txt, when that file exists (my computer only)
  - an email that isn't @example.com, or a phone number that isn't an obvious placeholder

PDFs are compressed, so their text is read with pypdf (in backend/.venv). Hits name the file and line only,
never the matching text. The patterns are shared with check_leaks.py.
"""
from __future__ import annotations

import argparse
import io
import re
import sys
from collections import Counter
from pathlib import Path

from check_leaks import EMAIL_RE, has_real_phone, read_lines

ROOT = Path(__file__).resolve().parent.parent
MAX_BYTES = 10 * 1024 * 1024
ALLOWED_TYPES = {".html", ".js", ".css", ".json", ".txt", ".pdf", ".woff2", ".woff", ".ttf", ".svg"}   # no pictures: their contents can't be checked
FONT_TYPES = {".woff2", ".woff", ".ttf"}
FORBIDDEN = {
    "127.0.0.1": re.compile(re.escape("127.0.0.1")),
    "/api": re.compile(r"/api(?![A-Za-z0-9_-])"),   # "/api/jobs", "/api${path}", not "/api-docs"
    "offerloop.db": re.compile(re.escape("offerloop.db")),
}
# PHONE_RE needs spaces or dashes. These catch the other ways to write one: +27821234567, 0821234567,
# 082.123.4567 and (021) 123 4567.
PLAIN_PHONE = re.compile(r"(?<![\w.+])(?:\+[1-9]\d{8,13}|0[1-8]\d{8}|0[1-8]\d\.\d{3}\.\d{4}|\(0[1-8]\d\)\s?\d{3}[ .-]?\d{4})(?![\w.]\w)")


def has_plain_phone(line: str) -> bool:
    """A real-looking number written without spaces. One that is nothing but zeros after the first few
    digits (+27000000000, the link behind the invented person's number) is a placeholder."""
    return any(not match.group().endswith("0000000") for match in PLAIN_PHONE.finditer(line))


def is_font_licence(rel: str, data: bytes) -> bool:
    """A font's licence names its authors, with their emails. Skipped only if it is the committed one, unchanged."""
    if not (rel.startswith("fonts/") and rel.endswith("/OFL.txt")):
        return False
    original = ROOT / "frontend" / "public" / rel
    return original.is_file() and original.read_bytes().replace(b"\r\n", b"\n") == data.replace(b"\r\n", b"\n")


def text_of(path: Path, data: bytes) -> str:
    """The readable text of a file. For a PDF: its pages, links and document properties."""
    if path.suffix.lower() != ".pdf":
        return data.decode("utf-8", errors="replace")
    from pypdf import PdfReader  # only needed for PDFs

    reader = PdfReader(io.BytesIO(data))
    parts = [page.extract_text() for page in reader.pages]
    if not all(part.strip() for part in parts):
        raise ValueError("a page without text: a scan or a picture can't be checked")
    parts += [str(value) for value in (reader.metadata or {}).values()]
    for page in reader.pages:
        for ref in page.get("/Annots") or []:
            action = ref.get_object().get("/A")
            if action and "/URI" in action:
                parts.append(str(action["/URI"]))
    return "\n".join(parts)


def check(folder: Path, terms: list[str]) -> list[str]:
    """Every problem found in the built folder."""
    if not (folder / "index.html").is_file():
        return [f"{folder}: no index.html here, so this isn't a built demo"]
    private = [re.compile(term, re.IGNORECASE) for term in terms]
    problems: list[str] = []
    for index, path in enumerate(sorted(p for p in folder.rglob("*") if p.is_file()), 1):
        real_name = rel = path.relative_to(folder).as_posix()
        kind = path.suffix.lower()
        if any(pattern.search(real_name) for pattern in private):
            rel = f"file {index}"   # the name itself is private, so no message may print it
            problems.append(f"{rel}: the file name matches a private term")
        if "private" in real_name.lower():
            problems.append(f"{rel}: the path contains \"private\"")
        if path.stat().st_size > MAX_BYTES:
            problems.append(f"{rel}: larger than 10 MB")
            continue
        if kind not in ALLOWED_TYPES:
            problems.append(f"{rel}: unexpected kind of file")
        if kind == ".pdf" and not real_name.startswith("demo/pdf/"):
            problems.append(f"{rel}: a PDF outside demo/pdf/")

        data = path.read_bytes()
        try:
            text = text_of(path, data)
        except Exception as error:  # a PDF we can't read is a PDF we can't vouch for
            problems.append(f"{rel}: couldn't be read ({type(error).__name__}), so it can't be checked")
            continue
        # Font files are compressed letter shapes: random bytes there look like emails and numbers.
        personal = kind not in FONT_TYPES and not is_font_licence(real_name, data)
        # PDF text breaks where a line wraps, so a two-word term is also looked for across the breaks.
        flat = re.sub(r"\s+", " ", text)
        if any(pattern.search(flat) for pattern in private):
            problems.append(f"{rel}: matches a private term")
        for number, line in enumerate(text.splitlines(), 1):
            where = f"{rel}:{number}"
            problems += [f"{where}: contains {name}" for name, pattern in FORBIDDEN.items() if pattern.search(line)]
            if not personal:
                continue
            for match in EMAIL_RE.finditer(line):
                domain = match.group(1).lower()
                if domain != "example.com" and not domain.endswith(".example.com"):
                    problems.append(f"{where}: an email address that isn't @example.com")
            if has_real_phone(line) or has_plain_phone(line):
                problems.append(f"{where}: something that looks like a phone number")
    return problems


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("folder", type=Path, help="the built demo, e.g. frontend/dist-demo")
    ap.add_argument("--terms", type=Path, default=ROOT / "private" / "leak_terms.txt", help="private terms, one per line")
    args = ap.parse_args(argv)

    terms = read_lines(args.terms)
    problems = check(args.folder, terms)
    kinds = Counter(p.suffix.lower() or "(none)" for p in args.folder.rglob("*") if p.is_file())
    print("Files in the demo: " + ", ".join(f"{count} {kind}" for kind, count in sorted(kinds.items())))
    if problems:
        print("DEMO CHECK FAILED:")
        for problem in problems:
            print("  " + problem)
        return 1
    print("Demo check passed" + (" (private terms included)." if terms else " (no private/leak_terms.txt here)."))
    return 0


if __name__ == "__main__":
    sys.exit(main())
