import pytest

from sensei import store, watcher
from sensei.watcher import clean_repos, detect, is_due
from tests.conftest import merged_pr

CLAUDE = "Fix\n\nCo-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
CODEX = "Fix\n\nCo-authored-by: Codex <codex@openai.com>"
CURSOR = "Fix\n\nCo-authored-by: Cursor Agent <cursoragent@cursor.com>"


# --- agent detection ---------------------------------------------------------

@pytest.mark.parametrize("body, messages, author, merged_by, expected", [
    ("Body\n🤖 Generated with [Claude Code](https://claude.com/claude-code)", [], "ana", None, ("claude", "ana")),
    ("", ["wip", CODEX], "ana", None, ("codex", "ana")),
    ("", [CURSOR], "ana", None, ("cursor", "ana")),
    ("", [CLAUDE], "ana", None, ("claude", "ana")),
    ("", ["plain human commit"], "ana", "bob", (None, "ana")),
    ("", [], "copilot-swe-agent[bot]", "bob", ("copilot", "bob")),       # bot PR: the merger owns it
    ("", [], "dependabot[bot]", "bob", (None, "dependabot[bot]")),       # not a coding agent
    (None, [], "ana", None, (None, "ana")),                              # PR with no description
])
def test_detect(body, messages, author, merged_by, expected):
    assert detect(body, messages, author, merged_by) == expected


def test_footer_beats_a_different_trailer():
    assert detect("🤖 Generated with [Claude Code](x)", [CODEX], "ana", None) == ("claude", "ana")


# --- repo names --------------------------------------------------------------

def test_clean_repos_accepts_urls_and_dedupes_case_insensitively():
    assert clean_repos(["a/b", "https://github.com/A/B/", " c/d "]) == ["a/b", "c/d"]


@pytest.mark.parametrize("bad", [["nope"], ["a/b/c"], ["a/b;rm"], ["a b/c"], "a/b", None, [f"o/r{i}" for i in range(21)]])
def test_clean_repos_rejects(bad):
    with pytest.raises(ValueError):
        clean_repos(bad)


def test_in_list_quotes_values_for_postgrest():
    assert store.in_list(["ecsquare/sensei-bot", 'we"ird']) == 'in.("ecsquare/sensei-bot","we\\"ird")'


# --- schedule ----------------------------------------------------------------

MIN = 60


@pytest.mark.parametrize("last, every, now, due", [
    (None, 60, 1000, True),           # never fetched
    (0, 60, 59 * MIN, False),         # hourly, 59 minutes later
    (0, 60, 60 * MIN, True),
    (0, 15, 14.6 * MIN, True),        # a 15-minute tick a few seconds early still counts
    (0, 15, 14 * MIN, False),
    (0, 1440, 23 * 60 * MIN, False),  # daily
])
def test_is_due(last, every, now, due):
    assert is_due(last, every, now) is due


def test_sync_skips_when_not_due(db, monkeypatch):
    calls = []
    monkeypatch.setattr(watcher, "fetch_new", lambda: calls.append(1))
    db.tables["settings"].append({"key": "last_sync_at", "value": 10**12})  # far future: never due
    assert watcher.sync() is False
    assert calls == []


def test_sync_runs_when_due_and_records_time(db, monkeypatch):
    monkeypatch.setattr(watcher, "fetch_new", lambda: None)
    assert watcher.sync() is True
    s = watcher.get_settings()
    assert s["last_sync_at"] > 0 and s["last_sync_error"] == ""


def test_forced_sync_runs_even_if_not_due(db, monkeypatch):
    monkeypatch.setattr(watcher, "fetch_new", lambda: None)
    db.tables["settings"].append({"key": "last_sync_at", "value": 10**12})
    assert watcher.sync(force=True) is True


def test_sync_records_errors_instead_of_raising(db, monkeypatch):
    def boom():
        raise RuntimeError("GitHub is down")
    monkeypatch.setattr(watcher, "fetch_new", boom)
    assert watcher.sync() is True
    assert watcher.get_settings()["last_sync_error"] == "GitHub is down"


# --- fetching from GitHub ------------------------------------------------------

REPO = "acme/app"
LIST = f"/repos/{REPO}/pulls?state=closed&sort=updated&direction=desc&per_page=30"


def test_fetch_new_stores_merged_prs_with_agent_and_owner(db, github):
    db.tables["repos"] = [{"full_name": REPO, "added_at": "1"}]
    pr = merged_pr(REPO, 7, message=CLAUDE)
    github.update({k: v for k, v in pr.items() if k != "list"})
    github[LIST] = [pr["list"], {"number": 8, "merged_at": None}]  # 8 was closed without merging
    watcher.fetch_new()
    (d,) = db.tables["deliverables"]
    assert (d["repo"], d["number"], d["agent"], d["owner"], d["files"]) == (REPO, 7, "claude", "ana", ["app.py"])
    assert (d["additions"], d["deletions"]) == (5, 1)
    assert db.tables["colleagues"] == [{"login": "ana", "name": "ana", "avatar_url": "https://github.com/ana.png"}]


def test_fetch_new_skips_prs_it_already_has(db, github):
    db.tables["repos"] = [{"full_name": REPO, "added_at": "1"}]
    db.tables["deliverables"] = [{"id": 1, "repo": REPO, "number": 7}]
    github[LIST] = [merged_pr(REPO, 7)["list"]]  # no detail responses: fetching them would fail
    watcher.fetch_new()
    assert len(db.tables["deliverables"]) == 1


def test_fetch_new_with_no_repos_does_nothing(db, github):
    watcher.fetch_new()
    assert db.tables["deliverables"] == []


def test_available_repos_is_cached(github):
    path = "/user/repos?visibility=public&affiliation=owner,collaborator,organization_member&sort=pushed&per_page=100"
    github[path] = [{"full_name": "ecsquare/x", "description": None}]
    assert watcher.available_repos() == [{"full_name": "ecsquare/x", "description": ""}]
    github[path] = []
    assert watcher.available_repos() == [{"full_name": "ecsquare/x", "description": ""}]  # still cached
