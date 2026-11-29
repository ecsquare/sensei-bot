"""Quizzes: pick the questions a learner needs, grade answers on the server, record points and mastery.

Answers never reach the browser before the learner answers. Explain-back answers are graded by Claude
with the grade-explanation skill.
"""
import time
from datetime import datetime, timezone

from . import claude, digest, store, watcher

QUIZ_SIZE = 5
POINTS = {"choice": 20, "explain": 40}
EXPLAIN_EVERY = 20  # seconds between explain-back gradings per learner: each one is a Claude run
_last_explain = {}  # ponytail: in-memory per-learner limit, resets on restart; fine for one Sprite

GRADE_SYSTEM = digest.skill("grade-explanation")
_s = {"type": "string"}
GRADE_SCHEMA = {"type": "object", "additionalProperties": False, "required": ["correct", "covered", "missing", "feedback"],
                "properties": {"correct": {"type": "boolean"}, "covered": {"type": "array", "items": _s},
                               "missing": {"type": "array", "items": _s}, "feedback": _s}}


class QuizError(Exception):
    def __init__(self, status, message):
        super().__init__(message)
        self.status = status


def _learner(learner_id):
    if not store.select("learners", select="id", id=f"eq.{int(learner_id)}"):
        raise QuizError(404, "Join Sensei first: that learner doesn't exist.")


def pick(learner_id, owner=None):
    """Up to QUIZ_SIZE current questions, ideas the learner doesn't know (or that changed since) first."""
    _learner(learner_id)
    repos = watcher.watched_repos()
    if not repos:
        return []
    ds = store.select("deliverables", select="id,number,title,url,repo,owner,merged_at,deliverable_ideas(idea_id,role)",
                      repo=store.in_list(repos), digested_at="not.is.null")
    if owner:
        ds = [d for d in ds if d["owner"] == owner]
    if not ds:
        return []
    by_id = {d["id"]: d for d in ds}
    changed_at = {}  # idea -> when a PR last introduced or changed it
    for d in ds:
        for x in d["deliverable_ideas"]:
            if x["role"] != "used":
                changed_at[x["idea_id"]] = max(changed_at.get(x["idea_id"], ""), d["merged_at"])
    known = {m["idea_id"]: m["mastered_at"] for m in store.select("mastery", learner_id=f"eq.{int(learner_id)}")}
    questions = store.select("quiz_questions", select="id,deliverable_id,idea_id,kind,question,options",
                             deliverable_id=f"in.({','.join(map(str, by_id))})", retired_at="is.null")
    ideas = {i["id"]: i["name"] for i in store.select("ideas", select="id,name", repo=store.in_list(repos))}

    def needs_learning(q):
        return q["idea_id"] not in known or known[q["idea_id"]] < changed_at.get(q["idea_id"], "")
    # unknown ideas first, newest changes first; one multiple-choice question per idea, plus at most one
    # explain-back (which may share its idea with a multiple-choice question)
    picked, seen_ideas, explains = [], set(), 0
    for q in sorted(questions, key=lambda q: (not needs_learning(q), -_ts(by_id[q["deliverable_id"]]["merged_at"]))):
        if q["kind"] == "explain":
            if explains:
                continue
            explains = 1
        elif q["idea_id"] in seen_ideas:
            continue
        else:
            seen_ideas.add(q["idea_id"])
        d = by_id[q["deliverable_id"]]
        picked.append({"id": q["id"], "kind": q["kind"], "question": q["question"], "options": q["options"],
                       "idea": ideas.get(q["idea_id"], ""), "deliverable": {k: d[k] for k in ("number", "title", "url", "repo")}})
        if len(picked) == QUIZ_SIZE:
            break
    picked.sort(key=lambda q: q["kind"] == "explain")  # explain-back last
    return picked


def _ts(iso):
    return datetime.fromisoformat(iso.replace("Z", "+00:00")).timestamp()


def grade(learner_id, question_id, choice=None, text=None):
    """Grade one answer, record it, and on a first correct answer add points and mastery."""
    _learner(learner_id)
    rows = store.select("quiz_questions", id=f"eq.{int(question_id)}")
    if not rows:
        raise QuizError(404, "That question doesn't exist.")
    q = rows[0]
    if q.get("retired_at"):
        raise QuizError(410, "This question is out of date: a newer change altered its idea.")
    result = {"explanation": q["explanation"], "answer": q["answer"]}
    if q["kind"] == "explain":
        text = (text or "").strip()
        if not 1 <= len(text) <= 2000:
            raise QuizError(400, "Write your explanation in 1 to 2000 characters.")
        now = time.time()
        if now - _last_explain.get(learner_id, 0) < EXPLAIN_EVERY:
            raise QuizError(429, "Sensei is still reading your last explanation. Try again in a few seconds.")
        _last_explain[learner_id] = now
        prompt = (f"Question: {q['question']}\nKey points:\n" + "\n".join(f"- {p}" for p in q["key_points"] or [])
                  + f"\nExplanation shown after answering: {q['explanation']}\n\nLearner's answer:\n{text}")
        try:
            verdict, _ = claude.structured(GRADE_SYSTEM, prompt, GRADE_SCHEMA)
        except claude.ClaudeError as e:
            raise QuizError(503, "Sensei can't grade explanations right now. Try again in a minute.") from e
        correct = bool(verdict["correct"])
        result |= {"covered": verdict["covered"], "missing": verdict["missing"], "feedback": verdict["feedback"]}
    else:
        if not isinstance(choice, int) or not 0 <= choice < len(q["options"] or []):
            raise QuizError(400, "Pick one of the options.")
        correct = choice == q["answer"]
    first = correct and not store.select("quiz_answers", select="id", learner_id=f"eq.{int(learner_id)}",
                                         question_id=f"eq.{q['id']}", correct="eq.true")
    points = POINTS["explain" if q["kind"] == "explain" else "choice"] if first else 0
    store.insert("quiz_answers", [{"learner_id": int(learner_id), "question_id": q["id"], "idea_id": q["idea_id"],
                                   "correct": correct, "points": points}])
    if correct:
        store.upsert("mastery", [{"learner_id": int(learner_id), "idea_id": q["idea_id"],
                                  "mastered_at": datetime.now(timezone.utc).isoformat()}], "learner_id,idea_id")
    d = store.select("deliverables", select="number,title,url", id=f"eq.{q['deliverable_id']}")
    return result | {"correct": correct, "points": points, "cite": d[0] if d else None}
