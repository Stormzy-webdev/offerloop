"""ClaudeCodeEngine: runs `claude -p` on the user's Claude subscription.

Flags (from https://code.claude.com/docs/en/cli-reference, checked against
`claude --help` for v2.1.325):
  -p                        print mode: answer once and exit
  --output-format json      one JSON object with result, structured_output, is_error, usage...
  --json-schema <schema>    the CLI validates the reply; it appears in "structured_output"
  --model <alias>           e.g. sonnet / haiku / opus (a setting)
  --tools ""                no built-in tools: Claude only reads and answers
  --strict-mcp-config       no MCP servers from the user's config
  --no-session-persistence  don't save this as a resumable session
  --system-prompt <text>    replace Claude Code's default system prompt with ours
Not used: --bare. It would skip more config, but it doesn't use the
subscription login (it needs an API key), which is exactly what we avoid.

Other safety measures:
- The prompt goes in on stdin (job adverts are too long and messy for arguments).
- Subscription only, never paid API billing: before each call it checks
  `claude auth status` says the login is a claude.ai subscription, and it
  removes ANTHROPIC_API_KEY and every other variable that could redirect
  billing (see _BILLING_ENV).
- It runs in an empty folder (private/claude-workdir), so it doesn't load
  this project's CLAUDE.md.
- CREATE_NO_WINDOW: no console window flashes up when the app runs it.
- It's a plain blocking subprocess run from a worker thread. asyncio
  subprocesses can fail under uvicorn's reload mode on Windows.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import threading
import time
from pathlib import Path

from .engine import AIError, EngineReply, Prompt

LOGIN_HELP = "Claude isn't logged in. Open a terminal, run:  claude  and type /login. Then try again."
INSTALL_HELP = (
    "The Claude Code CLI wasn't found. Install it from https://code.claude.com and log in, "
    "or use 'Copy prompt' to run the analysis in the Claude app."
)


def find_claude() -> str | None:
    """Full path to claude.exe or claude.cmd, or None.

    shutil.which tries each extension in PATHEXT (.EXE, .CMD, ...), so it
    finds either form of the launcher.
    """
    return shutil.which("claude")


def build_command(exe: str, prompt: Prompt) -> list[str]:
    return [
        exe,
        "-p",
        "--output-format", "json",
        "--json-schema", json.dumps(prompt.schema, separators=(",", ":"), ensure_ascii=False),
        "--model", prompt.model,
        "--tools", "",
        "--strict-mcp-config",
        "--no-session-persistence",
        "--system-prompt", prompt.system,
    ]


# Environment variables that could make the CLI bill something other than
# the Claude subscription: an API key, a token or proxy URL for another
# endpoint, or a cloud provider (Bedrock, Vertex, Foundry).
_BILLING_ENV = (
    "ANTHROPIC_API_KEY",
    "ANTHROPIC_AUTH_TOKEN",
    "ANTHROPIC_BASE_URL",
    "CLAUDE_CODE_USE_BEDROCK",
    "CLAUDE_CODE_USE_VERTEX",
    "CLAUDE_CODE_USE_FOUNDRY",
)


def clean_env() -> dict[str, str]:
    env = dict(os.environ)
    for name in _BILLING_ENV:
        env.pop(name, None)
    return env


def check_subscription_login(exe: str) -> None:
    """Refuse to run unless the CLI is logged in with a claude.ai subscription.

    `claude auth status` only reads the local login (no model call, no
    usage). If the CLI were logged in with an Anthropic Console (API) account,
    every analysis would be billed per token. That must never happen.
    """
    try:
        done = subprocess.run(
            [exe, "auth", "status"],
            capture_output=True,
            timeout=30,
            env=clean_env(),
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        status = json.loads(done.stdout.decode("utf-8", errors="replace"))
    except (subprocess.TimeoutExpired, json.JSONDecodeError, OSError):
        raise AIError("failed", "Couldn't check how Claude Code is logged in. Run  claude auth status  in a terminal.")
    if not status.get("loggedIn"):
        raise AIError("not_logged_in", LOGIN_HELP)
    if status.get("authMethod") != "claude.ai" or status.get("apiProvider", "firstParty") != "firstParty":
        raise AIError(
            "failed",
            "Claude Code is logged in with a paid API account, not your Claude subscription, so Offerloop "
            "won't use it. Run  claude  in a terminal, type /login and choose your Claude.ai account.",
        )


# ---- Recognising failures --------------------------------------------------
# How the CLI reports a usage limit in -p mode isn't documented (see the
# Phase 1 plan). These patterns come from the messages listed on
# https://code.claude.com/docs/en/errors. The raw output of every failure is
# saved with the analysis, so they can be tightened once a real one is seen.

_USAGE_LIMIT = re.compile(
    r"hit your (session|weekly|opus|sonnet|usage)?\s*limit|usage limit|rate[_ ]limit|limit reached",
    re.IGNORECASE,
)
_RESETS = re.compile(r"resets?\s+(?:at\s+)?([^\n.|]{1,40})", re.IGNORECASE)
_NOT_LOGGED_IN = re.compile(
    r"not logged in|please run /login|/login|invalid api key|authentication|unauthori[sz]ed|oauth token",
    re.IGNORECASE,
)


def classify_failure(text: str, api_error_status: object = None) -> AIError:
    """Turn the CLI's failure output into a plain-words AIError."""
    snippet = text.strip()[:400]
    if _USAGE_LIMIT.search(text) or api_error_status == 429:
        reset = _RESETS.search(text)
        resets_at = reset.group(1).strip() if reset else None
        when = f" It resets {resets_at}." if resets_at else ""
        return AIError(
            "usage_limit",
            f"You've hit your Claude usage limit.{when} "
            "You can use 'Copy prompt' to run this analysis in the Claude app instead.",
            raw_output=text,
            resets_at=resets_at,
        )
    if "credit balance is too low" in text.lower():
        # This message means the CLI tried paid API billing, not the subscription.
        return AIError(
            "failed",
            "Claude tried to use paid API credits instead of your subscription. "
            "Run  claude  in a terminal, type /login and choose your Claude account.",
            raw_output=text,
        )
    if _NOT_LOGGED_IN.search(text):
        return AIError("not_logged_in", LOGIN_HELP, raw_output=text)
    return AIError("failed", f"Claude Code failed: {snippet or 'no output'}", raw_output=text)


def parse_cli_output(stdout: str, stderr: str, returncode: int) -> EngineReply:
    """Read the CLI's JSON result and pull out the structured reply."""
    try:
        result = json.loads(stdout)
    except json.JSONDecodeError:
        # Not JSON at all: usually an error message printed before any work.
        raise classify_failure(f"{stdout}\n{stderr}") from None
    if not isinstance(result, dict):
        raise classify_failure(stdout)

    if result.get("is_error") or result.get("subtype") not in (None, "success") or returncode != 0:
        text = f"{result.get('result', '')}\n{result.get('subtype', '')}\n{stderr}"
        if result.get("subtype") == "error_max_structured_output_retries":
            raise AIError("invalid_reply", "Claude couldn't produce a reply in the right format.", raw_output=stdout)
        raise classify_failure(text, result.get("api_error_status"))

    data = result.get("structured_output")
    if data is None:
        # Fall back to the plain text result, in case it holds the JSON.
        try:
            data = json.loads(result.get("result") or "")
        except json.JSONDecodeError:
            raise AIError("invalid_reply", "Claude's reply had no structured output.", raw_output=stdout) from None

    usage = result.get("usage") or {}
    meta = {
        "duration_ms": result.get("duration_ms"),
        "input_tokens": (usage.get("input_tokens") or 0)
        + (usage.get("cache_creation_input_tokens") or 0)
        + (usage.get("cache_read_input_tokens") or 0),
        "output_tokens": usage.get("output_tokens"),
        "models": list((result.get("modelUsage") or {}).keys()),
    }
    return EngineReply(data=data, raw_output=stdout, meta=meta)


def _kill_tree(proc: subprocess.Popen) -> None:
    # claude may start child processes; /T stops the whole tree.
    subprocess.run(
        ["taskkill", "/PID", str(proc.pid), "/T", "/F"],
        capture_output=True,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )


class ClaudeCodeEngine:
    name = "claude_code"

    def __init__(self, workdir: Path, timeout_s: float = 180):
        self.workdir = workdir
        self.timeout_s = timeout_s

    def run(self, prompt: Prompt, cancel: threading.Event) -> EngineReply:
        exe = find_claude()
        if exe is None:
            raise AIError("not_installed", INSTALL_HELP)
        # Checked before every call (it takes under a second and costs
        # nothing), so a login change between calls is caught too.
        check_subscription_login(exe)
        self.workdir.mkdir(parents=True, exist_ok=True)

        proc = subprocess.Popen(
            build_command(exe, prompt),
            cwd=self.workdir,
            env=clean_env(),
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),  # 0 on non-Windows
        )

        # communicate() writes stdin and reads both pipes until the process
        # ends. It runs in a helper thread so this thread can keep watching
        # for a cancel click or the timeout, and kill the process if needed.
        output: dict[str, bytes] = {}

        def talk() -> None:
            out, err = proc.communicate(prompt.user.encode("utf-8"))
            output["out"], output["err"] = out, err

        talker = threading.Thread(target=talk, daemon=True)
        talker.start()
        deadline = time.monotonic() + self.timeout_s
        while talker.is_alive():
            talker.join(0.25)
            if cancel.is_set():
                _kill_tree(proc)
                raise AIError("cancelled", "Analysis cancelled.")
            if time.monotonic() > deadline:
                _kill_tree(proc)
                raise AIError(
                    "timeout",
                    f"Claude didn't answer within {int(self.timeout_s // 60)} minutes. Try again, "
                    "or use 'Copy prompt' to run it in the Claude app.",
                )

        stdout = output.get("out", b"").decode("utf-8", errors="replace")
        stderr = output.get("err", b"").decode("utf-8", errors="replace")
        return parse_cli_output(stdout, stderr, proc.returncode)
