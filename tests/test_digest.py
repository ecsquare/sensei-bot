import json
import subprocess

import pytest

from sensei import claude, digest, watcher
from sensei.digest import SCHEMA, prompt, save

ORIGINAL_STRUCTURED = claude.structured  # captured before the autouse guard replaces it

REPO = "ecsquare/demo"


def deliverable(db, id, number, merged_at, owner="ana", attempts=0):
    d = {"id": id, "repo": REPO, "number": number, "title": f"PR {number}", "author": owner, "owner": owner,
         "agent": "claude", "merged_at": merged_at, "digested_at": None, "digest_attempts": attempts, "risks": []}
    db.tables["deliverables"].append(d)
    return d


def idea(key, role="introduced", kind="concept", **kw):
    return {"key": key, "name": key.replace("-", " ").title(), "kind": kind, "explanation": f"about {key}",
            "why": "", "role": role, "note": "", **kw}


def mcq(key, kind="why", answer=1, options=("a", "b", "c", "d")):
    return {"idea_key": key, "kind": kind, "question": f"Why {key}?", "options": list(options), "answer": answer,
            "explanation": "because", "key_points": []}


NO_MAP = {"kind": "none", "reason": "docs only", "parts": [], "edges": [], "flows": [], "side_by_side": {"before": [], "after": []}}


def part(id, layer="logic", state="changed"):
    return {"id": id, "label": id.title(), "layer": layer, "state": state, "paths": [f"{id}.py"], "note": ""}


def result(ideas, quiz=(), links=(), risks=(), map=NO_MAP):
    return {"summary": "Links can now expire.", "intent": "feature", "ideas": list(ideas), "risks": list(risks),
            "links": list(links), "quiz": list(quiz), "map": map}


@pytest.fixture
def repo(db):
    db.tables["repos"] = [{"full_name": REPO, "added_at": "000001"}]
    return db


# --- saving a digest -----------------------------------------------------------

def test_first_digest_stores_ideas_roles_links_questions_and_summary(repo):
    first = deliverable(repo, 1, 1, "2026-11-27")
    pr2 = deliverable(repo, 2, 2, "2026-11-28")
    save(pr2, result(
        [idea("link-expiry"), idea("ttl-cap-30d", kind="decision", why="typos")],
        quiz=[mcq("ttl-cap-30d"),
              {"idea_key": "link-expiry", "kind": "explain", "question": "Explain old links", "options": [], "answer": -1,
               "explanation": "e", "key_points": ["plain string", "no expires"]}],
        links=[{"to_number": 1, "relation": "builds_on", "note": "extends format"},
               {"to_number": 99, "relation": "fixes", "note": "unknown PR is ignored"}],
        risks=[{"text": "Old links crash", "severity": "high"}]), "claude-opus-5-5")

    ideas = {i["key"]: i for i in repo.tables["ideas"]}
    assert set(ideas) == {"link-expiry", "ttl-cap-30d"}
    assert ideas["ttl-cap-30d"]["why"] == "typos" and ideas["link-expiry"]["why"] is None
    assert all(i["repo"] == REPO and i["owner"] == "ana" for i in ideas.values())
    assert {(x["idea_id"], x["role"]) for x in repo.tables["deliverable_ideas"]} == {(ideas["link-expiry"]["id"], "introduced"),
                                                                                      (ideas["ttl-cap-30d"]["id"], "introduced")}
    assert repo.tables["deliverable_links"] == [{"from_id": 2, "to_id": first["id"], "relation": "builds_on", "note": "extends format"}]
    kinds = sorted(q["kind"] for q in repo.tables["quiz_questions"])
    assert kinds == ["explain", "why"]
    explain = next(q for q in repo.tables["quiz_questions"] if q["kind"] == "explain")
    assert explain["options"] is None and explain["answer"] is None and explain["key_points"] == ["plain string", "no expires"]
    assert pr2["summary"] == "Links can now expire." and pr2["intent"] == "feature"
    assert pr2["risks"] == [{"text": "Old links crash", "severity": "high"}]
    assert pr2["digested_at"] and pr2["digest_model"] == "claude-opus-5-5" and pr2["digest_error"] is None


def test_later_pr_changes_an_existing_idea_instead_of_duplicating_it(repo):
    pr2 = deliverable(repo, 2, 2, "2026-11-28", owner="ana")
    pr4 = deliverable(repo, 4, 4, "2026-11-29", owner="bob")
    save(pr2, result([idea("link-expiry")], quiz=[mcq("link-expiry")]), "m")
    old_question = repo.tables["quiz_questions"][0]

    # Claude says "introduced" for a key that already exists: stored as a change
    save(pr4, result([idea("link-expiry", explanation="now purged at startup")], quiz=[mcq("link-expiry", kind="risk")]), "m")

    assert len(repo.tables["ideas"]) == 1
    expiry = repo.tables["ideas"][0]
    assert expiry["owner"] == "ana"                       # whoever introduced it keeps it
    assert expiry["explanation"] == "now purged at startup"
    roles = {x["deliverable_id"]: x["role"] for x in repo.tables["deliverable_ideas"]}
    assert roles == {2: "introduced", 4: "changed"}
    assert old_question["retired_at"]                     # its question may no longer be true
    new_question = next(q for q in repo.tables["quiz_questions"] if q["deliverable_id"] == 4)
    assert new_question.get("retired_at") is None


def test_using_an_idea_links_it_without_rewriting_it(repo):
    pr2 = deliverable(repo, 2, 2, "2026-11-28")
    pr3 = deliverable(repo, 3, 3, "2026-11-29")
    save(pr2, result([idea("link-expiry")]), "m")
    save(pr3, result([idea("link-expiry", role="used", explanation="should not overwrite")]), "m")
    assert repo.tables["ideas"][0]["explanation"] == "about link-expiry"
    assert {x["deliverable_id"]: x["role"] for x in repo.tables["deliverable_ideas"]} == {2: "introduced", 3: "used"}


def test_malformed_output_is_dropped_not_stored(repo):
    pr = deliverable(repo, 2, 2, "2026-11-28")
    save(pr, result(
        [idea("Not A Slug"), idea("ok-key")],
        quiz=[mcq("ok-key", answer=4), mcq("ok-key", options=("a", "b")), mcq("missing-idea"),
              {"idea_key": "ok-key", "kind": "explain", "question": "q", "options": [], "answer": -1, "explanation": "", "key_points": []},
              mcq("ok-key")]), "m")
    assert [i["key"] for i in repo.tables["ideas"]] == ["ok-key"]
    assert len(repo.tables["quiz_questions"]) == 1        # only the well-formed question survives


def test_redigesting_replaces_that_prs_questions(repo):
    pr = deliverable(repo, 2, 2, "2026-11-28")
    save(pr, result([idea("a")], quiz=[mcq("a"), mcq("a")]), "m")
    save(pr, result([idea("a")], quiz=[mcq("a")]), "m")
    assert len(repo.tables["quiz_questions"]) == 1


# --- the prompt -----------------------------------------------------------------

def test_prompt_has_text_only_and_known_ideas():
    d = {"repo": REPO, "number": 2, "author": "ana", "agent": "claude"}
    pr = {"title": "Add expiry", "body": "## Summary\nLinks expire."}
    text = prompt(d, pr, [{"commit": {"message": "Add ttl\n\nCo-Authored-By: Claude"}}],
                  [{"filename": "shortener.py", "patch": "@@ -1 +1 @@ SECRET_CODE"}],
                  [{"key": "link-persistence", "kind": "concept", "name": "Link persistence"}],
                  [{"number": 1, "title": "Persist links"}])
    assert "Links expire." in text and "Add ttl" in text and "shortener.py" in text
    assert "SECRET_CODE" not in text                       # diffs are never sent
    assert "link-persistence" in text and "#1: Persist links" in text


def test_system_prompt_is_the_explain_change_skill():
    assert not digest.SYSTEM.startswith("---") and "name: explain-change" not in digest.SYSTEM
    assert "## Chain lines" in digest.SYSTEM and "You never see the code" in digest.SYSTEM
    assert digest.skill("map-change").startswith("A map earns its place")
    assert "## Flows" in digest.SYSTEM                     # the map-change skill rides along


def test_redigesting_replaces_that_prs_idea_links(repo):
    pr = deliverable(repo, 2, 2, "2026-11-28")
    save(pr, result([idea("old-key")]), "m")
    save(pr, result([idea("new-key")]), "m")
    linked = {x["idea_id"] for x in repo.tables["deliverable_ideas"] if x["deliverable_id"] == 2}
    keys = {i["id"]: i["key"] for i in repo.tables["ideas"]}
    assert {keys[i] for i in linked} == {"new-key"}


# --- change maps ---------------------------------------------------------------------------------

def test_change_map_is_cleaned_and_stored(repo):
    pr = deliverable(repo, 2, 2, "2026-11-28")
    raw = {"kind": "before_after", "reason": "",
           "parts": [part("handler", "interface"), part("store", "data"), part("handler"), part("github", "external", "same"),
                     part("slack", "external", "same")],
           "edges": [{"from": "handler", "to": "store", "label": "reads links.json", "state": "changed", "when": "both"},
                     {"from": "handler", "to": "ghost", "label": "points nowhere", "state": "new", "when": "after"},
                     {"from": "github", "to": "slack", "label": "two outside services", "state": "same", "when": "both"},
                     {"from": "store", "to": "store", "label": "self loop", "state": "same", "when": "both"}],
           "flows": [{"id": "open", "title": "Open an expired link",
                      "before": [{"part": "handler", "note": "GET /code → url"}],
                      "after": [{"part": "handler", "note": "GET /code → entry"}, {"part": "ghost", "note": "dropped"},
                                {"part": "store", "note": "expired → 404 ="}]}],
           "side_by_side": {"before": ["a", "b", "c", "d", "e"], "after": ["x"]}}
    save(pr, result([idea("link-expiry")], map=raw), "m")
    m = pr["map"]
    assert [p["id"] for p in m["parts"]] == ["handler", "store", "github", "slack"]        # duplicate id dropped
    assert [(e["from"], e["to"]) for e in m["edges"]] == [("handler", "store")]            # dangling, external-external, self loop dropped
    assert [s["part"] for s in m["flows"][0]["after"]] == ["handler", "store"]
    assert m["flows"][0]["before"][0]["note"] == "GET /code → url"
    assert len(m["side_by_side"]["before"]) == 4


def test_after_only_map_has_no_before_steps(repo):
    pr = deliverable(repo, 2, 2, "2026-11-28")
    raw = {"kind": "after_only", "reason": "", "parts": [part("api", "interface", "new")], "edges": [],
           "flows": [{"id": "f", "title": "Delete a note", "before": [{"part": "api", "note": "x"}], "after": [{"part": "api", "note": "DELETE /id → 204"}]}],
           "side_by_side": {"before": [], "after": ["DELETE /id → 204"]}}
    save(pr, result([idea("note-deletion")], map=raw), "m")
    assert pr["map"]["flows"][0]["before"] == []


def test_no_map_keeps_the_reason(repo):
    pr = deliverable(repo, 2, 2, "2026-11-28")
    save(pr, result([idea("a")]), "m")
    assert pr["map"] == {"kind": "none", "reason": "docs only"}


def test_schema_requires_every_field():
    def check(node):
        if node.get("type") == "object":
            assert node["additionalProperties"] is False and set(node["required"]) == set(node["properties"])
            for v in node["properties"].values():
                check(v)
        if node.get("type") == "array":
            check(node["items"])
    check(SCHEMA)


# --- running pending digests ----------------------------------------------------------

def test_pending_digests_run_oldest_first_and_failures_are_recorded(repo, monkeypatch):
    monkeypatch.setenv("ANTHROPIC_TOKEN", "sk-ant-oat01-test")
    deliverable(repo, 3, 3, "2026-11-29")
    deliverable(repo, 1, 1, "2026-11-27")
    deliverable(repo, 2, 2, "2026-11-28", attempts=3)    # gave up after 3 attempts
    seen = []

    def fake_digest_one(d):
        seen.append(d["number"])
        if d["number"] == 3:
            raise claude.ClaudeError("Claude API error 529: overloaded")
    monkeypatch.setattr(digest, "digest_one", fake_digest_one)

    assert digest.digest_pending() == 2
    assert seen == [1, 3]
    failed = next(d for d in repo.tables["deliverables"] if d["number"] == 3)
    assert failed["digest_attempts"] == 1 and "overloaded" in failed["digest_error"]


def test_temporary_errors_dont_use_up_attempts_and_stop_the_run(repo, monkeypatch):
    monkeypatch.setenv("ANTHROPIC_TOKEN", "sk-ant-oat01-test")
    deliverable(repo, 1, 1, "2026-11-27")
    deliverable(repo, 2, 2, "2026-11-28")
    seen = []

    def rate_limited(d):
        seen.append(d["number"])
        raise claude.ClaudeError("rate limited", temporary=True)
    monkeypatch.setattr(digest, "digest_one", rate_limited)
    digest.digest_pending()
    assert seen == [1]                                     # no point hammering Claude for the rest
    assert repo.tables["deliverables"][0]["digest_attempts"] == 0
    assert repo.tables["deliverables"][0]["digest_error"] == "rate limited"


def test_no_token_means_no_digests(repo, monkeypatch):
    deliverable(repo, 1, 1, "2026-11-27")
    monkeypatch.setattr(digest, "digest_one", lambda d: pytest.fail("must not digest without a token"))
    assert digest.digest_pending() == 0


def test_digest_one_reads_text_then_saves(repo, github, monkeypatch):
    d = deliverable(repo, 2, 2, "2026-11-28")
    github["/repos/ecsquare/demo/pulls/2"] = {"title": "Add expiry", "body": "Links expire."}
    github["/repos/ecsquare/demo/pulls/2/commits?per_page=100"] = [{"commit": {"message": "Add ttl"}}]
    github["/repos/ecsquare/demo/pulls/2/files?per_page=100"] = [{"filename": "shortener.py"}]
    sent = {}

    def fake_structured(system, user, schema):
        sent["user"] = user
        return result([idea("link-expiry")]), "claude-opus-5-5"
    monkeypatch.setattr(claude, "structured", fake_structured)
    digest.digest_one(d)
    assert "Links expire." in sent["user"]
    assert d["digested_at"] and repo.tables["ideas"][0]["key"] == "link-expiry"


def test_pending_digests_run_even_when_no_fetch_is_due(db, monkeypatch):
    calls = []
    monkeypatch.setattr(watcher, "fetch_new", lambda: calls.append("fetch"))
    monkeypatch.setattr(digest, "digest_pending", lambda: calls.append("digest"))
    db.tables["settings"].append({"key": "last_sync_at", "value": 10**12})  # far future: fetch not due
    assert watcher.sync() is False
    assert calls == ["digest"]


def test_sync_runs_pending_digests_after_fetching(db, monkeypatch):
    order = []
    monkeypatch.setattr(watcher, "fetch_new", lambda: order.append("fetch"))
    monkeypatch.setattr(digest, "digest_pending", lambda: order.append("digest"))
    assert watcher.sync(force=True)
    assert order == ["fetch", "digest"]


# --- the Claude client (headless Claude Code) ------------------------------------------------

@pytest.fixture
def cli(monkeypatch):
    """Fake `claude -p`: records the call and returns the JSON result object we tell it to."""
    monkeypatch.setattr(claude, "structured", ORIGINAL_STRUCTURED)
    monkeypatch.setenv("ANTHROPIC_TOKEN", "sk-ant-oat01-test")
    monkeypatch.setenv("SENSEI_CLAUDE_BIN", "/bin/claude-fake")
    state = {"out": {"type": "result", "subtype": "success", "is_error": False, "structured_output": {"ok": True},
                     "modelUsage": {"claude-haiku-5-5": {}}}, "calls": []}

    def run(cmd, **kw):
        state["calls"].append({"cmd": cmd, **kw})
        if state.get("raise"):
            raise state["raise"]
        out = state["out"] if isinstance(state["out"], str) else json.dumps(state["out"])
        return subprocess.CompletedProcess(cmd, 0, stdout=out, stderr=state.get("stderr", ""))
    monkeypatch.setattr(claude.subprocess, "run", run)
    return state


def test_runs_claude_code_headless_with_schema_and_no_tools(cli):
    data, model = claude.structured("the system prompt", "the PR text", {"type": "object"})
    assert data == {"ok": True} and model == "claude-haiku-5-5"
    call = cli["calls"][0]
    cmd = call["cmd"]
    assert cmd[:2] == ["/bin/claude-fake", "-p"]
    assert cmd[cmd.index("--model") + 1] == "claude-haiku-5-5"
    assert cmd[cmd.index("--tools") + 1] == ""                       # no tools: it only reads and answers
    assert json.loads(cmd[cmd.index("--json-schema") + 1]) == {"type": "object"}
    assert cmd[cmd.index("--system-prompt") + 1] == "the system prompt"
    assert call["input"] == "the PR text"                            # PR text on stdin, not argv


def test_token_goes_through_the_environment_never_argv(cli, monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "should-not-leak")
    claude.structured("s", "u", {})
    call = cli["calls"][0]
    assert call["env"]["CLAUDE_CODE_OAUTH_TOKEN"] == "sk-ant-oat01-test"
    assert "ANTHROPIC_TOKEN" not in call["env"] and "ANTHROPIC_API_KEY" not in call["env"]
    assert not any("sk-ant" in part for part in call["cmd"])


def test_rate_limit_is_temporary(cli):
    cli["out"] = {"type": "result", "subtype": "error_during_execution", "is_error": True, "api_error_status": 429, "result": "rate limited"}
    with pytest.raises(claude.ClaudeError) as e:
        claude.structured("s", "u", {})
    assert e.value.temporary


def test_other_errors_count_as_failures(cli):
    cli["out"] = {"type": "result", "subtype": "error_max_structured_output_retries", "is_error": True, "result": "bad"}
    with pytest.raises(claude.ClaudeError) as e:
        claude.structured("s", "u", {})
    assert not e.value.temporary


def test_timeout_is_temporary(cli):
    cli["raise"] = subprocess.TimeoutExpired("claude", 180)
    with pytest.raises(claude.ClaudeError) as e:
        claude.structured("s", "u", {})
    assert e.value.temporary


def test_non_json_output_is_reported(cli):
    cli["out"], cli["stderr"] = "not json", "Invalid API key"
    with pytest.raises(claude.ClaudeError, match="Invalid API key"):
        claude.structured("s", "u", {})


def test_configured_needs_token_and_binary(monkeypatch, tmp_path):
    fake = tmp_path / "claude"
    fake.write_text("")
    monkeypatch.setenv("SENSEI_CLAUDE_BIN", str(fake))
    assert not claude.configured()                                   # no token
    monkeypatch.setenv("ANTHROPIC_TOKEN", "sk-ant-oat01-test")
    assert claude.configured()


def test_env_file_loader_does_not_override_and_skips_comments(tmp_path, monkeypatch):
    import sensei
    f = tmp_path / "s.env"
    f.write_text("# comment\nSENSEI_TEST_A=from-file\nSENSEI_TEST_B='quoted'\n\n")
    monkeypatch.setenv("SENSEI_TEST_A", "already-set")
    monkeypatch.delenv("SENSEI_TEST_B", raising=False)
    sensei._load_env_file(f)
    import os
    assert os.environ["SENSEI_TEST_A"] == "already-set" and os.environ["SENSEI_TEST_B"] == "quoted"
    sensei._load_env_file(tmp_path / "missing.env")      # a missing file is fine
    monkeypatch.delenv("SENSEI_TEST_B")
