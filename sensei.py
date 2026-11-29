"""Sensei: watches Factories' merged PRs and serves the interface.

Runs on a Fly.io Sprite and reads GitHub through the Sprites connector gateway.
Locally, set GITHUB_BASE=https://api.github.com and GITHUB_TOKEN=$(gh auth token).
"""
import hmac
import json
import os
import re
import sqlite3
import threading
import time
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).parent
DEFAULT_REPOS = os.environ.get("REPOS", "ecsquare/sensei-demo-factory").split(",")
ADMIN_TOKEN = os.environ.get("SENSEI_ADMIN_TOKEN")  # required to change settings when set
REPO_RE = re.compile(r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$")
MAX_REPOS = 20
GITHUB_BASE = os.environ.get(
    "GITHUB_BASE",
    "https://api.sprites.dev/v1/gateway/github/" + os.environ.get("GITHUB_CONN", "pUlkrR2zQmFpm6JJ3OhyOg"),
)
GITHUB_TOKEN = os.environ.get("GITHUB_TOKEN")  # only off-Sprite; the gateway injects credentials
POLL_EVERY = 20  # seconds; polling happens on demand, so a sleeping Sprite misses nothing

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


db = sqlite3.connect(os.environ.get("SENSEI_DB", ROOT / "sensei.db"), check_same_thread=False)
db.row_factory = sqlite3.Row
db.execute("""CREATE TABLE IF NOT EXISTS deliverables (
    repo TEXT, number INTEGER, title TEXT, body TEXT, url TEXT, author TEXT, owner TEXT,
    agent TEXT, merged_at TEXT, files TEXT, additions INTEGER, deletions INTEGER, seen_at REAL,
    PRIMARY KEY (repo, number))""")
db.execute("CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT)")


def get_repos():
    row = db.execute("SELECT value FROM settings WHERE key='repos'").fetchone()
    return json.loads(row["value"]) if row else DEFAULT_REPOS


def set_repos(repos):
    db.execute("INSERT OR REPLACE INTO settings VALUES ('repos', ?)", (json.dumps(repos),))
    db.commit()

lock = threading.Lock()  # ponytail: one global lock, fine for one Sprite and a handful of viewers
last_poll = {"at": 0.0, "error": None}


def poll():
    """Fetch newly merged PRs, at most once per POLL_EVERY seconds."""
    with lock:
        if time.time() - last_poll["at"] < POLL_EVERY:
            return
        last_poll["at"] = time.time()
        try:
            for repo in get_repos():
                for pr in gh(f"/repos/{repo}/pulls?state=closed&sort=updated&direction=desc&per_page=30"):
                    if not pr["merged_at"] or db.execute(
                        "SELECT 1 FROM deliverables WHERE repo=? AND number=?", (repo, pr["number"])
                    ).fetchone():
                        continue
                    n = pr["number"]
                    commits = gh(f"/repos/{repo}/pulls/{n}/commits?per_page=100")
                    files = gh(f"/repos/{repo}/pulls/{n}/files?per_page=100")
                    full = gh(f"/repos/{repo}/pulls/{n}")  # list view lacks merged_by and line counts
                    agent, owner = detect(
                        pr["body"], [c["commit"]["message"] for c in commits],
                        pr["user"]["login"], (full.get("merged_by") or {}).get("login"),
                    )
                    db.execute(
                        "INSERT INTO deliverables VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
                        (repo, n, pr["title"], pr["body"] or "", pr["html_url"], pr["user"]["login"], owner,
                         agent, pr["merged_at"], json.dumps([f["filename"] for f in files]),
                         full["additions"], full["deletions"], time.time()),
                    )
            db.commit()
            last_poll["error"] = None
        except Exception as e:  # keep serving what we have; the UI shows the error
            last_poll["error"] = str(e)


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        path = self.path.split("?")[0]
        if path == "/api/deliverables":
            poll()
            repos = get_repos()
            rows = [dict(r) | {"files": json.loads(r["files"])}
                    for r in db.execute("SELECT * FROM deliverables ORDER BY merged_at DESC") if r["repo"] in repos]
            return self.send(200, "application/json", json.dumps(
                {"deliverables": rows, "repos": repos, "polled_at": last_poll["at"], "error": last_poll["error"]}))
        if path == "/api/settings":
            return self.send(200, "application/json", json.dumps({"repos": get_repos(), "token_required": bool(ADMIN_TOKEN)}))
        pages = {"/": "ui.html", "/prototype": "prototype/ui-variants.html"}
        if path in pages and (ROOT / pages[path]).exists():
            return self.send(200, "text/html; charset=utf-8", (ROOT / pages[path]).read_text())
        self.send(404, "text/plain", "not found")

    def do_POST(self):
        if self.path != "/api/settings":
            return self.send(404, "text/plain", "not found")
        if ADMIN_TOKEN and not hmac.compare_digest(self.headers.get("X-Sensei-Token", ""), ADMIN_TOKEN):
            return self.json_error(403, "The admin token is missing or wrong.")
        length = int(self.headers.get("Content-Length") or 0)
        if length > 10_000:
            return self.json_error(413, "Request too large.")
        try:
            repos = clean_repos(json.loads(self.rfile.read(length) or b"{}").get("repos"))
            for r in set(repos) - set(get_repos()):
                try:
                    gh(f"/repos/{r}")
                except Exception:
                    raise ValueError(f"Sensei can't read {r}. Check the name, or grant the GitHub connector access to it.")
        except (ValueError, json.JSONDecodeError, AttributeError) as e:
            return self.json_error(400, str(e))
        with lock:
            set_repos(repos)
            last_poll["at"] = 0  # fetch the new repos on the next request
        self.send(200, "application/json", json.dumps({"repos": repos, "token_required": bool(ADMIN_TOKEN)}))

    def json_error(self, code, message):
        self.send(code, "application/json", json.dumps({"error": message}))

    def send(self, code, ctype, body):
        data = body.encode()
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))  # the Sprite proxy keeps connections open
        self.end_headers()
        self.wfile.write(data)


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 8080))
    print(f"Sensei watching {get_repos()} on :{port}")
    ThreadingHTTPServer(("", port), Handler).serve_forever()
