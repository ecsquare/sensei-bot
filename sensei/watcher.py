"""Watches Factories' merged PRs through the Sprites GitHub connector and stores them in Supabase.

Locally, set GITHUB_BASE=https://api.github.com and GITHUB_TOKEN=$(gh auth token).
"""
import json
import os
import re
import threading
import time
import urllib.request

from . import store

REPO_RE = re.compile(r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$")
MAX_REPOS = 20
GITHUB_BASE = os.environ.get(
    "GITHUB_BASE",
    "https://api.sprites.dev/v1/gateway/github/" + os.environ.get("GITHUB_CONN", "pUlkrR2zQmFpm6JJ3OhyOg"),
)
GITHUB_TOKEN = os.environ.get("GITHUB_TOKEN")  # only off-Sprite; the gateway injects credentials
SYNC_CHOICES = (15, 60, 360, 1440)  # minutes offered in settings

# Agent signals, most reliable first (see research/demo-repos branch).
FOOTERS = {"claude": "Generated with [Claude Code]"}
TRAILERS = [
    ("claude", re.compile(r"Co-Authored-By:.*noreply@anthropic\.com", re.I)),
    ("codex", re.compile(r"Co-Authored-By:.*codex@openai\.com", re.I)),
    ("cursor", re.compile(r"Co-Authored-By:.*cursoragent@cursor\.com", re.I)),
    ("copilot", re.compile(r"Co-Authored-By:.*\+Copilot@users\.noreply\.github\.com", re.I)),
]
AGENT_BOTS = {"copilot-swe-agent": "copilot", "devin-ai-integration": "devin", "claude": "claude"}


def detect(pr_body, commit_messages, author, merged_by):
    """Return (agent or None, owning Colleague) for one merged PR."""
    login = author.removesuffix("[bot]")
    if login in AGENT_BOTS:
        return AGENT_BOTS[login], merged_by or author
    for agent, footer in FOOTERS.items():
        if footer in (pr_body or ""):
            return agent, author
    for msg in commit_messages:
        for agent, pattern in TRAILERS:
            if pattern.search(msg):
                return agent, author
    return None, author


def clean_repos(repos):
    """Validate and dedupe a list of owner/name strings, or raise ValueError."""
    if not isinstance(repos, list):
        raise ValueError("repos must be a list")
    out = []
    for r in repos:
        r = str(r).strip().removeprefix("https://github.com/").strip("/")
        if not REPO_RE.match(r):
            raise ValueError(f"'{r}' is not owner/repo")
        if r.lower() not in (x.lower() for x in out):
            out.append(r)
    if len(out) > MAX_REPOS:
        raise ValueError(f"watch at most {MAX_REPOS} repos")
    return out


def gh(path):
    req = urllib.request.Request(GITHUB_BASE + path, headers={"Accept": "application/vnd.github+json"})
    if GITHUB_TOKEN:
        req.add_header("Authorization", "Bearer " + GITHUB_TOKEN)
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.load(r)


lock = threading.Lock()  # ponytail: one global lock, fine for one Sprite and a handful of viewers


def get_settings():
    return {r["key"]: r["value"] for r in store.select("settings")}


def is_due(last_at, every_minutes, now):
    """30 s of slack so a 15-minute tick never just misses a 15-minute interval."""
    return last_at is None or now - last_at >= every_minutes * 60 - 30


def sync(force=False):
    """Fetch new merges if the configured interval has passed (or when forced), then digest what's pending.

    Digests run on every call, not only when a fetch is due, so retries and a backlog don't wait for the
    next fetch. Returns True if a fetch ran."""
    from . import digest  # digest imports watcher
    with lock:
        s = get_settings()
        now = time.time()
        ran = force or is_due(s.get("last_sync_at"), s.get("sync_every_minutes", 60), now)
        if ran:
            try:
                fetch_new()
                err = ""
            except Exception as e:  # recorded and shown in the page; the next run retries
                err = str(e)[:500]
            store.upsert("settings", [{"key": "last_sync_at", "value": now}, {"key": "last_sync_error", "value": err}], "key")
        digest.digest_pending()  # per-PR failures are recorded on the PR itself
        return ran


def sync_in_background(force=False):
    """For requests: adding a repo or "Fetch now" shouldn't wait for digests."""
    threading.Thread(target=sync, kwargs={"force": force}, daemon=True, name="sensei-sync").start()


_available = {"at": 0.0, "repos": []}


def available_repos():
    """Public repos the GitHub connector's account can see, newest activity first (cached for a minute).

    Public only: Sensei's page is public, so listing private repos would leak their names.
    """
    if time.time() - _available["at"] > 60:
        repos = gh("/user/repos?visibility=public&affiliation=owner,collaborator,organization_member&sort=pushed&per_page=100")
        _available.update(at=time.time(), repos=[{"full_name": r["full_name"], "description": r["description"] or ""} for r in repos])
    return _available["repos"]


def watched_repos():
    return [r["full_name"] for r in store.select("repos", select="full_name", order="added_at")]


def fetch_new():
    """Store merged PRs from watched repos that Supabase doesn't have yet."""
    repos = watched_repos()
    if not repos:
        return
    known = {(d["repo"], d["number"]) for d in store.select("deliverables", select="repo,number", repo=store.in_list(repos))}
    for repo in repos:
        for pr in gh(f"/repos/{repo}/pulls?state=closed&sort=updated&direction=desc&per_page=30"):
            if not pr["merged_at"] or (repo, pr["number"]) in known:
                continue
            n = pr["number"]
            commits = gh(f"/repos/{repo}/pulls/{n}/commits?per_page=100")
            files = gh(f"/repos/{repo}/pulls/{n}/files?per_page=100")
            full = gh(f"/repos/{repo}/pulls/{n}")  # list view lacks merged_by and line counts
            agent, owner = detect(
                pr["body"], [c["commit"]["message"] for c in commits],
                pr["user"]["login"], (full.get("merged_by") or {}).get("login"),
            )
            store.upsert("colleagues", [{"login": owner, "name": owner, "avatar_url": f"https://github.com/{owner}.png"}], "login")
            store.upsert("deliverables", [{
                "repo": repo, "number": n, "title": pr["title"],  # the description is read only when digesting
                "url": pr["html_url"], "author": pr["user"]["login"], "owner": owner, "agent": agent,
                "merged_at": pr["merged_at"], "additions": full["additions"], "deletions": full["deletions"],
                "files": [f["filename"] for f in files],
            }], "repo,number")
