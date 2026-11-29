"""Sensei's HTTP API and page. Run: uvicorn sensei.app:app --port 8080"""
import hmac
import os
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path

from fastapi import FastAPI, Header, Request
from fastapi.responses import FileResponse, JSONResponse

from . import store, watcher

ADMIN_TOKEN = os.environ.get("SENSEI_ADMIN_TOKEN")  # required to change settings when set
app = FastAPI(title="Sensei", docs_url=None, redoc_url=None)


def error(code, message):
    return JSONResponse({"error": message}, status_code=code)


@app.get("/")
def page():
    return FileResponse(Path(__file__).parent / "ui.html")


def section(body, name):
    m = re.search(rf"^##\s*{name}[^\n]*\n(.*?)(?=^##|\Z)", body or "", re.S | re.M | re.I)
    return m.group(1).strip() if m else ""


def bullets(text):
    return [re.sub(r"\*\*", "", m) for m in re.findall(r"^\s*[-*]\s+(.+)$", text, re.M)]


@app.get("/api/state")
def state():
    """Everything the page shows. ponytail: whole-team reads, paginate when a team outgrows one response."""
    watcher.poll()
    try:
        repos = watcher.watched_repos()
        rows = store.select("deliverables", select="*,deliverable_ideas(idea_id)", repo=store.in_list(repos),
                            order="merged_at.desc") if repos else []
        owners = sorted({d["owner"] for d in rows})
        week_ago = (datetime.now(timezone.utc) - timedelta(days=7)).isoformat()
        result = {
            "repos": repos,
            "deliverables": [{
                **{k: v for k, v in d.items() if k != "deliverable_ideas"},
                "idea_ids": [x["idea_id"] for x in d["deliverable_ideas"]],
                "summary": (section(d["body"], "Summary").split("\n\n")[0] or d["body"].split("\n\n")[0]).strip()[:400],
                "risks": bullets(section(d["body"], "Risks")),
            } for d in rows],
            "colleagues": store.select("colleagues", login=store.in_list(owners)) if owners else [],
            "ideas": store.select("ideas", owner=store.in_list(owners)) if owners else [],
            "learners": store.select("learners", select="id,name"),
            "mastery": store.select("mastery", select="learner_id,idea_id,mastered_at"),
            "points": store.select("quiz_answers", select="learner_id,points", answered_at=f"gte.{week_ago}"),
        }
    except store.StoreError as e:
        return error(502, f"Sensei can't reach its database: {e}")
    return result | {"polled_at": watcher.last_poll["at"], "error": watcher.last_poll["error"]}


@app.post("/api/learners")
async def join(request: Request):
    name = str((await request.json()).get("name", "")).strip() if int(request.headers.get("content-length") or 0) < 1000 else ""
    if not 1 <= len(name) <= 40:
        return error(400, "Pick a name between 1 and 40 characters.")
    rows = store.request("POST", "learners", {"on_conflict": "name"}, [{"name": name}],
                         "resolution=merge-duplicates,return=representation")
    return {"id": rows[0]["id"], "name": rows[0]["name"]}


@app.get("/api/settings")
def get_settings():
    return {"repos": watcher.watched_repos(), "token_required": bool(ADMIN_TOKEN)}


@app.post("/api/settings")
async def save_settings(request: Request, x_sensei_token: str = Header(default="")):
    if ADMIN_TOKEN and not hmac.compare_digest(x_sensei_token, ADMIN_TOKEN):
        return error(403, "The admin token is missing or wrong.")
    if int(request.headers.get("content-length") or 0) > 10_000:
        return error(413, "Request too large.")
    try:
        repos = watcher.clean_repos((await request.json()).get("repos"))
    except (ValueError, AttributeError) as e:
        return error(400, str(e) or "Send JSON like {\"repos\": [\"owner/repo\"]}.")
    current = watcher.watched_repos()
    for r in set(repos) - set(current):
        try:
            watcher.gh(f"/repos/{r}")
        except Exception:
            return error(400, f"Sensei can't read {r}. Check the name, or grant the GitHub connector access to it.")
    with watcher.lock:
        store.upsert("repos", [{"full_name": r} for r in repos if r not in current], "full_name")
        removed = [r for r in current if r not in repos]
        if removed:
            store.delete("repos", full_name=store.in_list(removed))  # cascades to their deliverables
        watcher.last_poll["at"] = 0  # fetch the new repos on the next request
    return {"repos": watcher.watched_repos(), "token_required": bool(ADMIN_TOKEN)}
