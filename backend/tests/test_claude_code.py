"""ClaudeCodeEngine tests. None of these call Claude."""

import json
import sys
import threading

import pytest

from offerloop.ai import claude_code
from offerloop.ai.claude_code import ClaudeCodeEngine, build_command, classify_failure, clean_env, parse_cli_output
from offerloop.ai.engine import AIError, Prompt

PROMPT = Prompt(system="rules", user="data", schema={"type": "object"}, model="haiku")


def cli_result(**overrides) -> str:
    base = {"type": "result", "subtype": "success", "is_error": False, "result": "", "structured_output": {"ok": 1},
            "duration_ms": 1200, "usage": {"input_tokens": 10, "output_tokens": 5}}
    return json.dumps({**base, **overrides})


def test_command_uses_the_planned_flags():
    cmd = build_command("claude.exe", PROMPT)
    assert cmd[:2] == ["claude.exe", "-p"]
    joined = " ".join(cmd)
    for flag in ["--output-format json", "--model haiku", "--strict-mcp-config", "--no-session-persistence"]:
        assert flag in joined
    assert cmd[cmd.index("--tools") + 1] == ""
    assert "--bare" not in cmd  # would bypass the subscription login


@pytest.mark.parametrize(
    "name", ["ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN", "ANTHROPIC_BASE_URL", "CLAUDE_CODE_USE_BEDROCK", "CLAUDE_CODE_USE_VERTEX"]
)
def test_billing_variables_are_removed(monkeypatch, name):
    monkeypatch.setenv(name, "x")
    assert name not in clean_env()


def _auth_status(monkeypatch, status: dict):
    """Make `claude auth status` return the given JSON."""
    import subprocess

    fake = subprocess.CompletedProcess(args=[], returncode=0, stdout=json.dumps(status).encode(), stderr=b"")
    monkeypatch.setattr(claude_code.subprocess, "run", lambda *a, **k: fake)


def test_subscription_login_is_accepted(monkeypatch):
    _auth_status(monkeypatch, {"loggedIn": True, "authMethod": "claude.ai", "apiProvider": "firstParty", "subscriptionType": "pro"})
    claude_code.check_subscription_login("claude")


def test_api_account_login_is_refused(monkeypatch):
    _auth_status(monkeypatch, {"loggedIn": True, "authMethod": "console", "apiProvider": "firstParty"})
    with pytest.raises(AIError, match="paid API account"):
        claude_code.check_subscription_login("claude")


def test_cloud_provider_is_refused(monkeypatch):
    _auth_status(monkeypatch, {"loggedIn": True, "authMethod": "claude.ai", "apiProvider": "bedrock"})
    with pytest.raises(AIError, match="paid API account"):
        claude_code.check_subscription_login("claude")


def test_logged_out_is_reported(monkeypatch):
    _auth_status(monkeypatch, {"loggedIn": False})
    with pytest.raises(AIError) as caught:
        claude_code.check_subscription_login("claude")
    assert caught.value.kind == "not_logged_in"


def test_structured_output_is_returned():
    reply = parse_cli_output(cli_result(), "", 0)
    assert reply.data == {"ok": 1}
    assert reply.meta["duration_ms"] == 1200


def test_falls_back_to_json_in_result_text():
    reply = parse_cli_output(cli_result(structured_output=None, result='{"ok": 2}'), "", 0)
    assert reply.data == {"ok": 2}


@pytest.mark.parametrize(
    "text, kind",
    [
        ("You've hit your session limit · resets 3pm (Africa/Johannesburg)", "usage_limit"),
        ("Claude AI usage limit reached|1734364800", "usage_limit"),
        ("Invalid API key · Please run /login", "not_logged_in"),
        ("Not logged in. Please run /login", "not_logged_in"),
        ("Credit balance is too low", "failed"),
        ("Something unexpected", "failed"),
    ],
)
def test_failures_are_recognised(text, kind):
    assert classify_failure(text).kind == kind


def test_usage_limit_reset_time_is_extracted():
    error = classify_failure("You've hit your session limit · resets 3pm (Africa/Johannesburg)")
    assert error.resets_at == "3pm (Africa/Johannesburg)"
    assert "resets 3pm" in error.message


def test_error_result_in_json_is_classified():
    out = cli_result(is_error=True, subtype="error_during_execution", result="You've hit your weekly limit")
    with pytest.raises(AIError) as caught:
        parse_cli_output(out, "", 1)
    assert caught.value.kind == "usage_limit"


def test_plain_text_output_is_classified():
    with pytest.raises(AIError) as caught:
        parse_cli_output("Invalid API key · Please run /login", "", 1)
    assert caught.value.kind == "not_logged_in"


def test_missing_executable(monkeypatch, tmp_path):
    monkeypatch.setattr(claude_code, "find_claude", lambda: None)
    with pytest.raises(AIError) as caught:
        ClaudeCodeEngine(tmp_path).run(PROMPT, threading.Event())
    assert caught.value.kind == "not_installed"


def _fake_claude(monkeypatch, tmp_path, script: str):
    """Point the engine at a small Python script that pretends to be claude."""
    fake = tmp_path / "fake_claude.py"
    fake.write_text(script, encoding="utf-8")
    monkeypatch.setattr(claude_code, "find_claude", lambda: sys.executable)
    monkeypatch.setattr(claude_code, "check_subscription_login", lambda exe: None)
    monkeypatch.setattr(claude_code, "build_command", lambda exe, prompt: [exe, str(fake)])


def test_prompt_goes_through_stdin(monkeypatch, tmp_path):
    _fake_claude(monkeypatch, tmp_path, (
        "import sys, json\n"
        "data = sys.stdin.read()\n"
        "print(json.dumps({'type':'result','subtype':'success','is_error':False,'structured_output':{'echo':data}}))\n"
    ))
    reply = ClaudeCodeEngine(tmp_path / "work").run(PROMPT, threading.Event())
    assert reply.data == {"echo": "data"}


def test_cancel_stops_a_running_call(monkeypatch, tmp_path):
    _fake_claude(monkeypatch, tmp_path, "import time; time.sleep(30)\n")
    cancel = threading.Event()
    threading.Timer(0.5, cancel.set).start()
    with pytest.raises(AIError) as caught:
        ClaudeCodeEngine(tmp_path / "work").run(PROMPT, cancel)
    assert caught.value.kind == "cancelled"


def test_timeout_stops_a_slow_call(monkeypatch, tmp_path):
    _fake_claude(monkeypatch, tmp_path, "import time; time.sleep(30)\n")
    with pytest.raises(AIError) as caught:
        ClaudeCodeEngine(tmp_path / "work", timeout_s=0.5).run(PROMPT, threading.Event())
    assert caught.value.kind == "timeout"
