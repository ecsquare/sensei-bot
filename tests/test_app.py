import time

import pytest
from fastapi.testclient import TestClient

from sensei import app as app_module
from sensei import watcher

@pytest.fixture
def client(db, github):
    github["/user/repos?visibility=public&affiliation=owner,collaborator,organization_member&sort=pushed&per_page=100"] = [
        {"full_name": "ecsquare/demo", "description": "demo"}, {"full_name": "ecsquare/notes", "description": None}]
    db.tables["repos"] = [{"full_name": "ecsquare/demo", "added_at": "000001"}]
    return TestClient(app_module.app)


# --- /api/state -------------------------------------------------------------------

def test_state_returns_digests_and_reads_only(db, client, monkeypatch):
    monkeypatch.setattr(watcher, "fetch_new", lambda: pytest.fail("the page must not fetch from GitHub"))
    base = {"repo": "ecsquare/demo", "owner": "ana", "digest_attempts": 0, "digested_at": None, "summary": None, "risks": []}
    db.tables["deliverables"] = [
        {**base, "id": 1, "number": 2, "title": "Expiry", "merged_at": "2026-11-28", "digested_at": "2026-11-29",
         "summary": "Links can now expire.", "risks": [{"text": "Old links crash", "severity": "high"}]},
        {**base, "id": 2, "number": 1, "title": "Persist", "merged_at": "2026-11-27", "digest_attempts": 3},
        {**base, "id": 4, "number": 3, "title": "Validate", "merged_at": "2026-11-26"},
        {**base, "id": 3, "repo": "other/unwatched", "number": 9, "title": "Hidden", "owner": "zed", "merged_at": "2026-11-29"},
    ]
    db.tables["deliverable_ideas"] = [{"deliverable_id": 1, "idea_id": 42, "role": "introduced"},
                                      {"deliverable_id": 1, "idea_id": 43, "role": "used"}]
    db.tables["colleagues"] = [{"login": "ana", "name": "Ana", "avatar_url": None}, {"login": "zed", "name": "Zed", "avatar_url": None}]
    r = client.get("/api/state").json()
    assert [d["number"] for d in r["deliverables"]] == [2, 1, 3]  # newest first, unwatched repo excluded
    done, failed, pending = r["deliverables"]
    assert done["summary"] == "Links can now expire." and done["risks"][0]["severity"] == "high"
    assert done["idea_ids"] == [42, 43] and done["changed_idea_ids"] == [42]  # "used" doesn't make mastery stale
    assert (done["digest"], failed["digest"], pending["digest"]) == ("done", "failed", "pending")
    assert "body" not in done
    assert [c["login"] for c in r["colleagues"]] == ["ana"]
    assert r["sync"] == {"every_minutes": 60, "last_at": None, "error": None}


def test_state_reports_database_errors(db, client):
    db.fail = True
    r = client.get("/api/state")
    assert r.status_code == 502 and "database" in r.json()["error"]


# --- /api/learners ------------------------------------------------------------------

def test_join_is_idempotent_by_name(client):
    first = client.post("/api/learners", json={"name": "  Rihab "}).json()
    again = client.post("/api/learners", json={"name": "Rihab"}).json()
    assert first == again == {"id": 1, "name": "Rihab"}


@pytest.mark.parametrize("name", ["", "   ", "x" * 41])
def test_join_rejects_bad_names(client, name):
    assert client.post("/api/learners", json={"name": name}).status_code == 400


# --- /api/settings ------------------------------------------------------------------

def test_settings_lists_connector_repos_and_frequency(client):
    r = client.get("/api/settings").json()
    assert r["repos"] == ["ecsquare/demo"]
    assert [a["full_name"] for a in r["available"]] == ["ecsquare/demo", "ecsquare/notes"]
    assert r["sync"]["every_minutes"] == 60 and r["sync_choices"] == [15, 60, 360, 1440]


def test_adding_a_repo_outside_the_connector_list_is_refused(db, client):
    r = client.post("/api/settings", json={"repos": ["ecsquare/demo", "torvalds/linux"]})
    assert r.status_code == 400 and "torvalds/linux" in r.json()["error"]
    assert [x["full_name"] for x in db.tables["repos"]] == ["ecsquare/demo"]


def test_adding_a_repo_saves_it_and_fetches_right_away(db, client, monkeypatch):
    forced = []
    monkeypatch.setattr(watcher, "sync_in_background", lambda force=False: forced.append(force))
    r = client.post("/api/settings", json={"repos": ["ecsquare/demo", "ecsquare/notes"]})
    assert r.status_code == 200 and r.json()["repos"] == ["ecsquare/demo", "ecsquare/notes"]
    assert forced == [True]


def test_removing_a_repo_deletes_its_deliverables(db, client, monkeypatch):
    monkeypatch.setattr(watcher, "sync_in_background", lambda force=False: pytest.fail("removing must not fetch"))
    db.tables["deliverables"] = [{"id": 1, "repo": "ecsquare/demo", "number": 1}]
    assert client.post("/api/settings", json={"repos": []}).json()["repos"] == []
    assert db.tables["deliverables"] == []


@pytest.mark.parametrize("value", [5, "60", None, 61])
def test_frequency_must_be_one_of_the_choices(client, value):
    assert client.post("/api/settings", json={"sync_every_minutes": value}).status_code == 400


def test_frequency_is_saved(client):
    assert client.post("/api/settings", json={"sync_every_minutes": 15}).json()["sync"]["every_minutes"] == 15


def test_settings_body_must_be_an_object(client):
    assert client.post("/api/settings", json=["a/b"]).status_code == 400


# --- /api/sync ------------------------------------------------------------------------

def test_scheduled_tick_fetches_only_when_due(db, client, monkeypatch):
    runs = []
    monkeypatch.setattr(watcher, "fetch_new", lambda: runs.append(1))
    assert client.post("/api/sync").json()["ran"] is True      # never fetched before
    assert client.post("/api/sync").json()["ran"] is False     # hourly: not due again yet
    assert runs == [1]


def test_fetch_now_runs_in_background_at_most_once_a_minute(db, client, monkeypatch):
    started = []
    monkeypatch.setattr(watcher, "sync_in_background", lambda force=False: started.append(force))
    db.tables["settings"].append({"key": "last_sync_at", "value": time.time() - 10})
    assert client.post("/api/sync?force=true").status_code == 429
    db.tables["settings"][-1]["value"] = time.time() - 120
    assert client.post("/api/sync?force=true").json()["started"] is True
    assert started == [True]
