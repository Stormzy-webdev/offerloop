"""Stop private details from reaching the public repo.

Two layers:
  1. Always on (also in CI): no file from private/ tracked, no database / .env / PDF files tracked,
     no real-looking email address or phone number in a tracked text file.
  2. Only when private/leak_terms.txt exists (my computer only): scan the working tree and the history
     for those terms. The terms name real details, so the list itself never goes in the repo.

private/leak_terms.txt: one regular expression per line, blank lines and lines starting with # ignored.
private/leak_allow.txt (optional): things already accepted, one per line:
    path:<prefix>   ignore term hits in files under this path
    commit:<sha>    ignore term hits in this (already pushed) commit

Usage:
  python scripts/check_leaks.py                  # layer 1, plus layer 2 if the terms file exists
  python scripts/check_leaks.py --pre-push       # for the git hook: read pushed refs from stdin
Exit code 1 on any hit. Hits print file and line only, never the matching text.
"""
from __future__ import annotations

import argparse
import re
import subprocess
import sys
from pathlib import Path

ZERO_SHA = "0" * 40
BAD_SUFFIXES = (".db", ".sqlite", ".env", ".pdf")
# Sample CV PDFs of the invented demo person are fine under these folders.
PDF_OK_PREFIXES = ("docs/", "frontend/public/demo/pdf/")
# Generated files full of package author emails, not mine.
SKIP_CONTENT_SCAN = ("package-lock.json",)
# Third-party files: licences name their authors.
SKIP_CONTENT_PREFIXES = (".claude/skills/", "frontend/public/fonts/")

EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@([A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)+)")
# A country code or area code, then groups split by a space or dash, like "+00 000 000 0000" or
# "00000 000000" (zeros here so this comment does not match itself). Needs separators, so plain numbers
# like 1234567890 or version strings do not match.
PHONE_RE = re.compile(
    r"(?<![\w.])(?:\+\d{1,3}[ -]?)?(?:\(\d{2,5}\)|\d{2,5})[ -](?:\d{3,4}[ -]\d{3,4}|\d{6})(?![\w.])"
)
OK_EMAIL_DOMAINS = ("example.com", "example.org", "example.net", "users.noreply.github.com")


def has_real_phone(line: str) -> bool:
    """A phone-like number that isn't a placeholder. A number with no digit other than 0
    (+27 00 000 0000, after the country code) is obviously invented. Also used by check_demo_build.py."""
    return any(re.search(r"[1-9]", re.sub(r"^\+\d+", "", m.group())) for m in PHONE_RE.finditer(line))


def git(repo: Path, *args: str) -> str:
    out = subprocess.run(
        ["git", "-C", str(repo), *args], capture_output=True, text=True, encoding="utf-8", errors="replace"
    )
    if out.returncode not in (0, 1):  # 1 = "no match" for grep
        # Don't echo the arguments: they can hold the private terms.
        raise RuntimeError(f"git {args[0]} failed: {out.stderr.strip()[:80]}")
    return out.stdout


def tracked_files(repo: Path) -> list[str]:
    return [f for f in git(repo, "ls-files").splitlines() if f]


def layer1(repo: Path) -> list[str]:
    """Problems that never depend on my private terms."""
    problems: list[str] = []
    for f in tracked_files(repo):
        low = f.lower()
        if low.startswith("private/"):
            problems.append(f"{f}: a file from private/ is tracked")
        if low.endswith(BAD_SUFFIXES) and not (low.endswith(".pdf") and low.startswith(PDF_OK_PREFIXES)):
            problems.append(f"{f}: this kind of file must not be tracked")
        if low.endswith(SKIP_CONTENT_SCAN) or low.startswith(SKIP_CONTENT_PREFIXES):
            continue
        path = repo / f
        try:
            data = path.read_bytes()
        except OSError:
            continue
        if b"\0" in data:  # binary
            continue
        for n, line in enumerate(data.decode("utf-8", errors="replace").splitlines(), 1):
            for m in EMAIL_RE.finditer(line):
                if not m.group(1).lower().endswith(OK_EMAIL_DOMAINS):
                    problems.append(f"{f}:{n}: an email address that is not an example one")
            if has_real_phone(line):
                problems.append(f"{f}:{n}: something that looks like a phone number")
    return problems


def read_lines(path: Path) -> list[str]:
    if not path.exists():
        return []
    lines = path.read_text(encoding="utf-8-sig").splitlines()
    return [x.strip() for x in lines if x.strip() and not x.lstrip().startswith("#")]


def layer2(repo: Path, refs: list[str]) -> list[str]:
    """Scan the working tree and the history of `refs` for my private terms."""
    terms = read_lines(repo / "private" / "leak_terms.txt")
    if not terms:
        return []
    pattern = "|".join(f"({t})" for t in terms)
    allow = read_lines(repo / "private" / "leak_allow.txt")
    allow_paths = tuple(a[5:] for a in allow if a.startswith("path:"))
    allow_commits = {a[7:] for a in allow if a.startswith("commit:")}

    problems: list[str] = []
    # Working tree (private/ is untracked, but exclude it anyway).
    out = git(repo, "grep", "-n", "-I", "-i", "-E", pattern, "--", ".", ":!private")
    for line in out.splitlines():
        f, n = (line.split(":", 2) + [""])[:2]
        if not f.startswith(allow_paths or ("\0",)):
            problems.append(f"{f}:{n}: matches a private term (working tree)")
    # History of every ref being pushed.
    for ref in refs:
        out = git(repo, "log", ref, "-i", "-G" + pattern, "--format=%H", "--", ".", ":!private")
        for sha in out.split():
            if not any(sha.startswith(c) for c in allow_commits):
                problems.append(f"commit {sha[:10]}: matches a private term (history of {ref[:10]})")
    return problems


def pushed_refs_from_stdin() -> list[str]:
    """The git pre-push hook gets lines: <local ref> <local sha> <remote ref> <remote sha>."""
    refs = []
    for line in sys.stdin.read().splitlines():
        parts = line.split()
        if len(parts) >= 2 and parts[1] != ZERO_SHA:  # all zeros = deleting a branch
            refs.append(parts[1])
    return refs


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--repo", type=Path, default=Path(__file__).resolve().parent.parent)
    ap.add_argument("--pre-push", action="store_true", help="read the refs being pushed from stdin")
    args = ap.parse_args(argv)

    repo = args.repo
    refs = pushed_refs_from_stdin() if args.pre_push else ["HEAD"]
    if args.pre_push and not refs:
        refs = []  # nothing but deletions: still scan the tree

    problems = layer1(repo)
    has_terms = bool(read_lines(repo / "private" / "leak_terms.txt"))
    if has_terms:
        problems += layer2(repo, refs)

    if problems:
        print("LEAK CHECK FAILED:")
        for p in problems:
            print("  " + p)
        return 1
    print("Leak check passed" + (" (both layers)." if has_terms else " (layer 1 only: no private/leak_terms.txt here)."))
    return 0


if __name__ == "__main__":
    sys.exit(main())
