"""Sensei's HTTP API and page. Run: uvicorn sensei.app:app --port 8080"""
import time
from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, JSONResponse

from . import digest, quiz, scheduler, store, watcher


@asynccontextmanager
async def lifespan(_app):
    scheduler.start()  # fetches on the interval set in Settings, while the Sprite is awake
    yield


app = FastAPI(title="Sensei", docs_url=None, redoc_url=None, lifespan=lifespan)


def error(code, message):
    return JSONResponse({"error": message}, status_code=code)


@app.get("/")
def page():
    return FileResponse(Path(__file__).parent / "ui.html")


@app.get("/api/state")
def state():
    """Everything the page shows, read from Supabase only; GitHub is fetched by the schedule.

    ponytail: whole-team reads, paginate when a team outgrows one response."""
    try:
        repos = watcher.watched_repos()
        rows = store.select("deliverables", select="*,deliverable_ideas(idea_id,role)", repo=store.in_list(repos),
                            order="merged_at.desc") if repos else []
        owners = sorted({d["owner"] for d in rows})
        week_ago = (datetime.now(timezone.utc) - timedelta(days=7)).isoformat()
        result = {
            "repos": repos,
            "deliverables": [{
                **{k: v for k, v in d.items() if k != "deliverable_ideas"},
                "idea_ids": [x["idea_id"] for x in d["deliverable_ideas"]],
                # introduced or changed: what makes an earlier understanding of the idea stale
                "changed_idea_ids": [x["idea_id"] for x in d["deliverable_ideas"] if x["role"] != "used"],
                "digest": "done" if d["digested_at"] else "failed" if d["digest_attempts"] >= digest.MAX_ATTEMPTS else "pending",
            } for d in rows],
            "colleagues": store.select("colleagues", login=store.in_list(owners)) if owners else [],
            "ideas": store.select("ideas", owner=store.in_list(owners)) if owners else [],
            "learners": store.select("learners", select="id,name"),
            "mastery": store.select("mastery", select="learner_id,idea_id,mastered_at"),
            "points": store.select("quiz_answers", select="learner_id,points", answered_at=f"gte.{week_ago}"),
            "sync": sync_info(watcher.get_settings()),
        }
    except store.StoreError as e:
        return error(502, f"Sensei can't reach its database: {e}")
    return result


def sync_info(s):
    return {"every_minutes": s.get("sync_every_minutes", 60), "last_at": s.get("last_sync_at"), "error": s.get("last_sync_error") or None}


@app.post("/api/sync")
def sync(force: bool = False):
    """Fetch if due; force=true is the "Fetch now" button, allowed once a minute so the public page can't hammer GitHub.

    Routine fetches come from the in-process scheduler (sensei/scheduler.py)."""
    s = watcher.get_settings()
    if force and not watcher.is_due(s.get("last_sync_at"), 1.5, time.time()):
        return error(429, "Sensei fetched less than a minute ago. Try again shortly.")
    if force:  # digests can take minutes; don't hold the request open
        watcher.sync_in_background(force=True)
        return {"started": True, **sync_info(s)}
    return {"ran": watcher.sync(), **sync_info(watcher.get_settings())}


@app.post("/api/learners")
async def join(request: Request):
    name = str((await request.json()).get("name", "")).strip() if int(request.headers.get("content-length") or 0) < 1000 else ""
    if not 1 <= len(name) <= 40:
        return error(400, "Pick a name between 1 and 40 characters.")
    rows = store.request("POST", "learners", {"on_conflict": "name"}, [{"name": name}],
                         "resolution=merge-duplicates,return=representation")
    return {"id": rows[0]["id"], "name": rows[0]["name"]}


@app.get("/api/quiz")
def get_quiz(learner: int, owner: str | None = None):
    """Questions only: answers, key points and explanations stay on the server until the learner answers."""
    try:
        return {"questions": quiz.pick(learner, owner)}
    except quiz.QuizError as e:
        return error(e.status, str(e))


@app.post("/api/answers")
async def answer(request: Request):
    if int(request.headers.get("content-length") or 0) > 10_000:
        return error(413, "Answer too long.")
    body = await request.json()
    if not isinstance(body, dict) or not isinstance(body.get("learner_id"), int) or not isinstance(body.get("question_id"), int):
        return error(400, "Send learner_id and question_id, plus choice or text.")
    try:
        return quiz.grade(body["learner_id"], body["question_id"], body.get("choice"), body.get("text"))
    except quiz.QuizError as e:
        return error(e.status, str(e))


@app.get("/api/settings")
def get_settings():
    try:
        available = watcher.available_repos()
    except Exception:
        return error(502, "Sensei can't list repos through the GitHub connector right now.")
    return {"repos": watcher.watched_repos(), "available": available, "sync": sync_info(watcher.get_settings()),
            "sync_choices": watcher.SYNC_CHOICES}


@app.post("/api/settings")
async def save_settings(request: Request):
    """Anyone with the page can change settings, but repos only to ones the GitHub connector already sees."""
    if int(request.headers.get("content-length") or 0) > 10_000:
        return error(413, "Request too large.")
    body = await request.json()
    if not isinstance(body, dict):
        return error(400, "Send a JSON object.")
    if "sync_every_minutes" in body:
        if body["sync_every_minutes"] not in watcher.SYNC_CHOICES:
            return error(400, f"Choose one of {', '.join(map(str, watcher.SYNC_CHOICES))} minutes.")
        store.upsert("settings", [{"key": "sync_every_minutes", "value": body["sync_every_minutes"]}], "key")
    if "repos" not in body:
        return get_settings()
    try:
        repos = watcher.clean_repos(body["repos"])
    except ValueError as e:
        return error(400, str(e))
    current = watcher.watched_repos()
    allowed = {a["full_name"].lower() for a in watcher.available_repos()}
    for r in set(repos) - set(current):
        if r.lower() not in allowed:
            return error(400, f"{r} isn't one of the public repos your GitHub connector can see.")
    with watcher.lock:
        store.upsert("repos", [{"full_name": r} for r in repos if r not in current], "full_name")
        removed = [r for r in current if r not in repos]
        if removed:
            store.delete("repos", full_name=store.in_list(removed))  # cascades to their deliverables
    if set(repos) - set(current):
        watcher.sync_in_background(force=True)  # show a newly added repo's history right away
    return get_settings()
