"""Claude via the Anthropic API, authenticated by ANTHROPIC_TOKEN.

ANTHROPIC_TOKEN is an OAuth token (sk-ant-oat01-...), sent as a Bearer token with the OAuth beta. It comes from
the environment: on the Sprite from ~/.sensei.env (mode 600, loaded in sensei/__init__.py), locally
from the git-ignored .env. Never log it or return it from an endpoint.
"""
import json
import os

import anthropic

MODEL = os.environ.get("SENSEI_MODEL", "claude-opus-5-5")
EFFORT = os.environ.get("SENSEI_EFFORT", "medium")
FALLBACKS = os.environ.get("SENSEI_FALLBACKS", "1") == "1"  # re-run a refused request on another model, server-side

_client = None


class ClaudeError(Exception):
    def __init__(self, message, temporary=False):
        super().__init__(message)
        self.temporary = temporary  # rate limits, outages, network: not the PR's fault, retry without counting


def _token():
    return os.environ.get("ANTHROPIC_TOKEN", "").strip()


def configured():
    return bool(_token())



def client():
    global _client
    if _client is None:
        _client = anthropic.Anthropic(auth_token=_token(), timeout=120, max_retries=2)  # Authorization: Bearer
    return _client


def structured(system, user, schema, max_tokens=8000):
    """One request whose answer is JSON matching `schema`. Returns (data, model that answered)."""
    # one anthropic-beta header carries every beta, so they all go through `betas`
    betas = ["oauth-2025-04-20"] + (["server-side-fallback-2026-07-01"] if FALLBACKS else [])
    extra = {"fallbacks": "default"} if FALLBACKS else {}
    try:
        r = client().beta.messages.create(
            model=MODEL, max_tokens=max_tokens, system=system,
            messages=[{"role": "user", "content": user}],
            output_config={"effort": EFFORT, "format": {"type": "json_schema", "schema": schema}},
            betas=betas, **extra,
        )
    except anthropic.RateLimitError as e:
        raise ClaudeError(f"rate limited: {e.message}", temporary=True) from e
    except anthropic.APIStatusError as e:
        raise ClaudeError(f"Claude API error {e.status_code}: {e.message}", temporary=e.status_code >= 500) from e
    except anthropic.APIConnectionError as e:
        raise ClaudeError(f"can't reach Claude: {e}", temporary=True) from e
    if r.stop_reason == "refusal":
        raise ClaudeError("Claude declined to digest this change")
    if r.stop_reason == "max_tokens":
        raise ClaudeError("the digest was cut off (max_tokens)")
    text = next((b.text for b in r.content if b.type == "text"), None)
    if text is None:
        raise ClaudeError("Claude returned no text")
    return json.loads(text), r.model
