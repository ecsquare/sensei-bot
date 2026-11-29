"""Claude via the Claude Code CLI (`claude -p`), authenticated by a setup token.

ANTHROPIC_TOKEN holds the token from `claude setup-token` (sk-ant-oat01-...). It reaches the CLI as
CLAUDE_CODE_OAUTH_TOKEN in the child's environment, the prompt goes in on stdin, so neither appears in
the process list. On the Sprite the token lives in ~/.sensei.env (mode 600, loaded in sensei/__init__.py);
locally in the git-ignored .env. Never log it or return it from an endpoint.
"""
import json
import os
import shutil
import subprocess
import tempfile
from pathlib import Path

MODEL = os.environ.get("SENSEI_MODEL", "claude-haiku-5-5")
TIMEOUT = 180  # seconds per digest


class ClaudeError(Exception):
    def __init__(self, message, temporary=False):
        super().__init__(message)
        self.temporary = temporary  # rate limits, outages, timeouts: not the PR's fault, retry without counting


def _token():
    return os.environ.get("ANTHROPIC_TOKEN", "").strip()


def _binary():
    if os.environ.get("SENSEI_CLAUDE_BIN"):
        return os.environ["SENSEI_CLAUDE_BIN"]
    found = shutil.which("claude") or str(Path.home() / ".local/bin/claude")  # the service's PATH may lack ~/.local/bin
    return found if Path(found).exists() else None


def configured():
    return bool(_token() and _binary())


def structured(system, user, schema):
    """One headless Claude Code run whose answer is JSON matching `schema`. Returns (data, model that answered)."""
    env = {k: v for k, v in os.environ.items() if k not in ("ANTHROPIC_API_KEY", "ANTHROPIC_TOKEN")}
    env["CLAUDE_CODE_OAUTH_TOKEN"] = _token()
    cmd = [_binary(), "-p", "--model", MODEL, "--tools", "", "--no-session-persistence",
           "--output-format", "json", "--json-schema", json.dumps(schema), "--system-prompt", system]
    with tempfile.TemporaryDirectory() as cwd:  # empty folder: no CLAUDE.md or project settings get picked up
        try:
            run = subprocess.run(cmd, input=user, capture_output=True, text=True, env=env, cwd=cwd, timeout=TIMEOUT)
        except subprocess.TimeoutExpired as e:
            raise ClaudeError(f"Claude took longer than {TIMEOUT}s", temporary=True) from e
    try:
        out = json.loads(run.stdout)
    except json.JSONDecodeError as e:
        raise ClaudeError(f"Claude Code failed: {(run.stderr or run.stdout).strip()[-300:]}") from e
    if out.get("is_error") or out.get("subtype") != "success":
        status = out.get("api_error_status") or 0
        raise ClaudeError(f"Claude Code error ({out.get('subtype')}, {status or 'no status'}): {str(out.get('result'))[:300]}",
                          temporary=status == 429 or status >= 500)
    if not isinstance(out.get("structured_output"), dict):
        raise ClaudeError("Claude returned no structured output")
    return out["structured_output"], next(iter(out.get("modelUsage") or {}), MODEL)
