"""Sensei's HTTP API and page. Run: uvicorn sensei.app:app --port 8080"""
import hmac
import os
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


@app.get("/api/deliverables")
def deliverables():
    watcher.poll()
    try:
        repos = watcher.watched_repos()
        rows = store.select("deliverables", repo=store.in_list(repos), order="merged_at.desc") if repos else []
    except store.StoreError as e:
        return error(502, f"Sensei can't reach its database: {e}")
    return {"deliverables": rows, "repos": repos, "polled_at": watcher.last_poll["at"], "error": watcher.last_poll["error"]}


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
