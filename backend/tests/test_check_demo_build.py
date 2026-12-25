"""Tests for scripts/check_demo_build.py. Temporary folders, invented content and an invented "private term"."""
import importlib.util
import io
import sys
from pathlib import Path

import pytest
from pypdf import PdfWriter

SCRIPTS = Path(__file__).resolve().parents[2] / "scripts"
sys.path.insert(0, str(SCRIPTS))  # the guard imports check_leaks, which sits next to it
spec = importlib.util.spec_from_file_location("check_demo_build", SCRIPTS / "check_demo_build.py")
guard = importlib.util.module_from_spec(spec)
spec.loader.exec_module(guard)

TERM = "zebratron"  # an invented word standing in for a real private term


@pytest.fixture
def dist(tmp_path):
    """A small, clean built demo."""
    folder = tmp_path / "dist-demo"
    write(folder, "index.html", "<!doctype html><title>Offerloop</title>")
    write(folder, "demo/data.json", '{"email": "thandi@example.com", "phone": "+27 00 000 0000", "site": "a@thandi.example.com"}')
    write(folder, "assets/app.js", 'fetch("./demo/data.json"); const link = "tel:+27000000000"; const docs = "/api-docs";')
    return folder


def write(folder: Path, name: str, content: str | bytes) -> None:
    path = folder / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(content if isinstance(content, bytes) else content.encode())


def run(folder: Path) -> list[str]:
    return guard.check(folder, [TERM, "zebra works"])


def test_a_clean_build_passes(dist, tmp_path):
    assert run(dist) == []
    terms = tmp_path / "terms.txt"
    terms.write_text(TERM + "\n")
    assert guard.main([str(dist), "--terms", str(terms)]) == 0


def test_an_empty_folder_does_not_pass(tmp_path):
    assert run(tmp_path)


def blank_pdf() -> bytes:
    """A PDF with no text on its page, like a scanned CV."""
    writer = PdfWriter()
    writer.add_blank_page(200, 200)
    out = io.BytesIO()
    writer.write(out)
    return out.getvalue()


# Realistic-looking values are written in two halves, or check_leaks.py would flag this file itself.
@pytest.mark.parametrize("name, content", [
    ("private/notes.txt", "x"),
    ("assets/a.js", "fetch('http://127.0.0.1:8770')"),
    ("assets/a.js", 'fetch("/api/jobs")'),
    ("assets/a.js", "fetch(`/api${path}`)"),
    ("assets/a.js", "open('offerloop.db')"),
    ("assets/a.js", f"const who = '{TERM.upper()}'"),
    (f"assets/{TERM}.js", "x"),
    ("demo/data.json", '{"email": "someone@' 'gmail.com"}'),
    ("demo/data.json", '{"phone": "+27 82 ' '123 4567"}'),
    ("demo/data.json", '{"phone": "0821' '234567"}'),
    ("demo/data.json", '{"phone": "tel:+2782' '1234567"}'),
    ("demo/data.json", '{"phone": "0215' '550123"}'),
    ("demo/data.json", '{"phone": "082.' '123.4567"}'),
    ("demo/data.json", '{"phone": "(021) ' '555 0123"}'),
    ("assets/a.js", "built at Zebra\nWorks"),   # a term split by a line break
    ("assets/screen.png", b"x"),
    ("demo/pdf/scan.pdf", blank_pdf()),
    ("demo/offerloop-copy.db", b"x"),
    ("assets/app.js.map", "{}"),
    ("notes.pdf", b"not a pdf"),
    ("demo/pdf/broken.pdf", b"not a pdf"),
    ("assets/big.js", b"x" * (guard.MAX_BYTES + 1)),
    ("fonts/geist/OFL.txt", "Somebody (somebody@" "gmail.com)"),  # not the committed licence
], ids=lambda value: str(value)[:40])   # short test names: one of the files is over 10 MB
def test_anything_private_fails(dist, name, content):
    write(dist, name, content)
    assert run(dist)


def test_hits_never_print_the_matching_text(dist, capsys, tmp_path):
    write(dist, "assets/a.js", f"{TERM} someone@" "gmail.com")
    write(dist, f"assets/{TERM}.map", f"{TERM} http://127.0.0.1")   # the file name is private too
    terms = tmp_path / "terms.txt"
    terms.write_text(TERM + "\n")
    assert guard.main([str(dist), "--terms", str(terms)]) == 1
    out = capsys.readouterr().out
    assert TERM not in out and "gmail" not in out


def test_the_committed_font_licence_is_accepted(dist):
    original = Path(__file__).resolve().parents[2] / "frontend" / "public" / "fonts" / "geist" / "OFL.txt"
    write(dist, "fonts/geist/OFL.txt", original.read_bytes())
    assert run(dist) == []


def test_the_committed_sample_pdfs_are_readable_and_clean(dist):
    pdfs = sorted((Path(__file__).resolve().parents[2] / "frontend" / "public" / "demo" / "pdf").glob("*.pdf"))
    assert pdfs
    write(dist, f"demo/pdf/{pdfs[0].name}", pdfs[0].read_bytes())
    assert run(dist) == []
