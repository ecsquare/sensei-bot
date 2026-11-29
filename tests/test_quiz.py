import pytest
from fastapi.testclient import TestClient

from sensei import app as app_module
from sensei import claude, quiz

REPO = "ecsquare/demo"


@pytest.fixture
def world(db, monkeypatch):
    """Two digested PRs by ana: #1 introduces idea 10, #2 changes idea 10 and introduces idea 11."""
    monkeypatch.setattr(quiz, "_last_explain", {})
    db.tables["repos"] = [{"full_name": REPO, "added_at": "000001"}]
    db.tables["learners"] = [{"id": 1, "name": "Rihab"}]
    base = {"repo": REPO, "owner": "ana", "url": "u", "digested_at": "2026-11-29"}
    db.tables["deliverables"] = [{**base, "id": 1, "number": 1, "title": "Persist", "merged_at": "2026-11-27T10:00:00Z"},
                                 {**base, "id": 2, "number": 2, "title": "Expiry", "merged_at": "2026-11-28T10:00:00Z"},
                                 {**base, "id": 3, "number": 3, "title": "Not read yet", "merged_at": "2026-11-29T10:00:00Z", "digested_at": None}]
    db.tables["ideas"] = [{"id": 10, "repo": REPO, "name": "Link storage"}, {"id": 11, "repo": REPO, "name": "Link expiry"}]
    db.tables["deliverable_ideas"] = [{"deliverable_id": 1, "idea_id": 10, "role": "introduced"},
                                      {"deliverable_id": 2, "idea_id": 10, "role": "changed"},
                                      {"deliverable_id": 2, "idea_id": 11, "role": "introduced"}]
    q = lambda id, d, idea, kind="why", **kw: {"id": id, "deliverable_id": d, "idea_id": idea, "kind": kind, "question": f"Q{id}",  # noqa: E731
                                               "options": ["a", "b", "c", "d"], "answer": 2, "explanation": "because", "key_points": None,
                                               "retired_at": None, **kw}
    db.tables["quiz_questions"] = [
        q(100, 1, 10, retired_at="2026-11-28"),                         # retired when #2 changed idea 10
        q(101, 2, 10), q(102, 2, 11), q(103, 2, 11, "risk"),
        q(104, 2, 11, "explain", options=None, answer=None, key_points=["expires after ttl", "404 after"]),
        q(105, 2, 10, "explain", options=None, answer=None, key_points=["x"]),
    ]
    return db


@pytest.fixture
def api(world):
    return TestClient(app_module.app)


def test_quiz_hides_answers_and_skips_retired_and_undigested(api):
    qs = api.get("/api/quiz?learner=1").json()["questions"]
    ids = [q["id"] for q in qs]
    assert 100 not in ids                                                 # retired
    assert all(set(q) == {"id", "kind", "question", "options", "idea", "deliverable"} for q in qs)  # no answer leaks
    choices = [q for q in qs if q["kind"] != "explain"]
    assert len({q["idea"] for q in choices}) == len(choices) == 2       # one multiple-choice question per idea
    assert sum(q["kind"] == "explain" for q in qs) == 1 and qs[-1]["kind"] == "explain"  # one explain-back, last


def test_quiz_puts_ideas_you_dont_know_first(world, api):
    world.tables["mastery"] = [{"learner_id": 1, "idea_id": 11, "mastered_at": "2026-11-29T12:00:00Z"}]
    first = api.get("/api/quiz?learner=1").json()["questions"][0]
    assert first["idea"] == "Link storage"


def test_quiz_for_unknown_learner_is_404(api):
    assert api.get("/api/quiz?learner=99").status_code == 404


def test_quiz_scoped_to_another_colleague_is_empty(api):
    assert api.get("/api/quiz?learner=1&owner=bob").json() == {"questions": []}


def test_right_choice_scores_once_and_records_mastery(world, api):
    r = api.post("/api/answers", json={"learner_id": 1, "question_id": 101, "choice": 2}).json()
    assert r["correct"] and r["points"] == 20 and r["answer"] == 2 and r["explanation"] == "because"
    assert r["cite"]["number"] == 2
    assert [(m["learner_id"], m["idea_id"]) for m in world.tables["mastery"]] == [(1, 10)]
    again = api.post("/api/answers", json={"learner_id": 1, "question_id": 101, "choice": 2}).json()
    assert again["correct"] and again["points"] == 0                     # no farming the leaderboard
    assert [a["points"] for a in world.tables["quiz_answers"]] == [20, 0]


def test_wrong_choice_records_no_points_or_mastery(world, api):
    r = api.post("/api/answers", json={"learner_id": 1, "question_id": 102, "choice": 0}).json()
    assert not r["correct"] and r["points"] == 0 and r["answer"] == 2
    assert world.tables["mastery"] == [] and world.tables["quiz_answers"][0]["correct"] is False


@pytest.mark.parametrize("body, status", [
    ({"learner_id": 1, "question_id": 101, "choice": 7}, 400),
    ({"learner_id": 1, "question_id": 101}, 400),
    ({"learner_id": 1, "question_id": 999, "choice": 0}, 404),
    ({"learner_id": 1, "question_id": 100, "choice": 2}, 410),           # retired
    ({"learner_id": 99, "question_id": 101, "choice": 2}, 404),
    ({"learner_id": "1", "question_id": 101, "choice": 2}, 400),
])
def test_bad_answers_are_refused(api, body, status):
    assert api.post("/api/answers", json=body).status_code == status


def test_explain_back_is_graded_by_claude_with_the_skill(world, api, monkeypatch):
    seen = {}

    def grader(system, user, schema):
        seen.update(system=system, user=user)
        return {"correct": True, "covered": ["expires after ttl"], "missing": ["404 after"], "feedback": "You got the TTL."}, "m"
    monkeypatch.setattr(claude, "structured", grader)
    r = api.post("/api/answers", json={"learner_id": 1, "question_id": 104, "text": "links die after their ttl"}).json()
    assert r["correct"] and r["points"] == 40 and r["missing"] == ["404 after"] and r["feedback"] == "You got the TTL."
    assert "Judge meaning, not wording" in seen["system"] and "links die after their ttl" in seen["user"]
    assert "- 404 after" in seen["user"]


def test_explain_back_is_rate_limited_per_learner(world, api, monkeypatch):
    monkeypatch.setattr(claude, "structured", lambda *a: ({"correct": False, "covered": [], "missing": ["x"], "feedback": "f"}, "m"))
    assert api.post("/api/answers", json={"learner_id": 1, "question_id": 104, "text": "first"}).status_code == 200
    assert api.post("/api/answers", json={"learner_id": 1, "question_id": 105, "text": "second"}).status_code == 429


def test_explain_back_when_claude_is_down(world, api, monkeypatch):
    def down(*a):
        raise claude.ClaudeError("rate limited", temporary=True)
    monkeypatch.setattr(claude, "structured", down)
    r = api.post("/api/answers", json={"learner_id": 1, "question_id": 104, "text": "anything"})
    assert r.status_code == 503 and world.tables["quiz_answers"] == []   # nothing recorded


def test_empty_explanation_is_refused(api):
    assert api.post("/api/answers", json={"learner_id": 1, "question_id": 104, "text": "  "}).status_code == 400
