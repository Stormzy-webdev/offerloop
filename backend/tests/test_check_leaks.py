"""Tests for scripts/check_leaks.py. Temporary git repos, invented content and an invented "private term"."""
import importlib.util
import subprocess
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "check_leaks.py"
spec = importlib.util.spec_from_file_location("check_leaks", SCRIPT)
check_leaks = importlib.util.module_from_spec(spec)
spec.loader.exec_module(check_leaks)

TERM = "zebratron"  # an invented word standing in for a real private term


def git(repo: Path, *args: str) -> None:
    subprocess.run(["git", "-C", str(repo), *args], check=True, capture_output=True)


@pytest.fixture
def repo(tmp_path):
    git(tmp_path, "init", "-q")
    git(tmp_path, "config", "user.email", "t@example.com")
    git(tmp_path, "config", "user.name", "Test")
    (tmp_path / ".gitignore").write_text("private/\n")  # same rule as the real repo
    return tmp_path


def commit(repo: Path, files: dict[str, str | bytes], force: bool = False) -> None:
    for name, content in files.items():
        p = repo / name
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(content if isinstance(content, bytes) else content.encode())
    git(repo, "add", "-f", "-A") if force else git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", "x")


def test_clean_repo_passes(repo):
    commit(repo, {"a.py": "print('hi')\n", "docs/mail.txt": "write to thandi@example.com\n"})
    assert check_leaks.main(["--repo", str(repo)]) == 0


def test_tracked_private_file_fails(repo):
    commit(repo, {"private/notes.txt": "x"}, force=True)
    assert any("private/" in p for p in check_leaks.layer1(repo))


@pytest.mark.parametrize("name", ["app.db", "data.sqlite", "prod.env", "cv.pdf"])
def test_forbidden_file_types_fail(repo, name):
    commit(repo, {name: b"x"})
    assert check_leaks.layer1(repo)


def test_pdf_allowed_under_docs(repo):
    commit(repo, {"docs/sample.pdf": b"%PDF"})
    assert check_leaks.layer1(repo) == []


def test_pdf_allowed_in_the_demo_pdf_folder_only(repo):
    commit(repo, {"frontend/public/demo/pdf/Thandi_CV.pdf": b"%PDF"})
    assert check_leaks.layer1(repo) == []
    commit(repo, {"frontend/public/other/CV.pdf": b"%PDF"})
    assert any("must not be tracked" in p for p in check_leaks.layer1(repo))


def test_real_looking_email_and_phone_fail(repo):
    # Built from pieces so this test file does not trip the check itself.
    email = "thandi" + "@" + "harbor.co.za"
    phone = "+44 " + "7700 " + "900123"
    commit(repo, {"a.txt": f"mail {email}\n", "b.txt": f"call {phone}\n"})
    problems = check_leaks.layer1(repo)
    assert any("a.txt:1" in p for p in problems)
    assert any("b.txt:1" in p for p in problems)


def test_placeholder_phone_and_plain_numbers_pass(repo):
    commit(repo, {"a.json": '{"phone": "+27 00 000 0000", "n": 1234567890, "v": "1.2.3"}\n'})
    assert check_leaks.layer1(repo) == []


def test_terms_file_catches_working_tree_and_history(repo):
    commit(repo, {"private/leak_terms.txt": f"# comment\n{TERM}\n"}, force=True)
    git(repo, "rm", "-q", "--cached", "private/leak_terms.txt")
    commit(repo, {"a.txt": f"I worked at {TERM.upper()} once\n"})
    git(repo, "rm", "-q", "a.txt")
    git(repo, "commit", "-q", "-m", "remove")
    # File is gone from the tree but still in history.
    problems = check_leaks.layer2(repo, ["HEAD"])
    # The commit that added it and the one that removed it both touch the term.
    assert problems and all("history" in p for p in problems)
    assert TERM not in " ".join(problems).lower()  # never prints the term


def test_terms_hit_in_working_tree_then_allow_list(repo):
    (repo / "private").mkdir()
    (repo / "private" / "leak_terms.txt").write_text(f"{TERM}\n")
    commit(repo, {"vendor/lib.md": f"{TERM}\n"})
    assert check_leaks.main(["--repo", str(repo)]) == 1
    (repo / "private" / "leak_allow.txt").write_text("path:vendor/\ncommit:" + _head(repo)[:10] + "\n")
    assert check_leaks.main(["--repo", str(repo)]) == 0


def test_no_terms_file_means_layer1_only(repo, capsys):
    commit(repo, {"a.txt": f"{TERM}\n"})
    assert check_leaks.main(["--repo", str(repo)]) == 0
    assert "layer 1 only" in capsys.readouterr().out


def _head(repo: Path) -> str:
    return subprocess.run(
        ["git", "-C", str(repo), "rev-parse", "HEAD"], capture_output=True, text=True, check=True
    ).stdout.strip()
