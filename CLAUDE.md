# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

Sensei is a Fly.io Hacksgiving 2026 entry. It watches the pull requests that teammates' coding agents (Claude, Codex, Cursor, Copilot) merge, and helps a developer keep up through a chat page with briefings, a change graph, quizzes, belts and a leaderboard. Use the vocabulary in `GLOSSARY.md` (Colleague, Factory, Agent, Deliverable, Change graph, Mastery…) in code, UI copy and docs. Planning and past decisions live in `.scratch/sensei-mvp/map.md` and its tickets.

## Commands

```sh
uv venv -p 3.13 .venv && uv pip install -p .venv/bin/python -r requirements-dev.txt   # setup (Sprite runs 3.13)
.venv/bin/python -m pytest -q                                   # all tests, offline
.venv/bin/python -m pytest -q tests/test_app.py::test_frequency_is_saved   # one test

set -a; . ./.env; set +a                                        # loads DATABASE_URL (Supabase session pooler)
.venv/bin/alembic upgrade head                                  # migrate Supabase
.venv/bin/alembic check                                         # sensei/db.py must match migrations: expect "No new upgrade operations detected"

./deploy.sh                                                     # migrates first, then copies to the Sprite and restarts uvicorn
```

Run locally without the Sprite (the connector gateway returns 401 off-Sprite, so point at the real APIs):

```sh
SUPABASE_REST=https://<ref>.supabase.co/rest/v1 SUPABASE_KEY=<sb_secret_...> \
GITHUB_BASE=https://api.github.com GITHUB_TOKEN=$(gh auth token) \
.venv/bin/uvicorn sensei.app:app --reload --port 8765
```

For an end-to-end check without Supabase, run `postgres:17-alpine` and `postgrest/postgrest:v12.2.3` in Docker, `alembic upgrade head` against the Postgres, and set `SUPABASE_REST` to the PostgREST URL.

## Architecture

**Runtime.** One FastAPI app (`sensei/app.py`) runs as a uvicorn service on the Sprite `sensei` (public URL `https://sensei-blv2m.sprites.app`, port 8080). It has no secrets: GitHub and Supabase are reached only through the **Sprites connector gateway** (`https://api.sprites.dev/v1/gateway/<provider>/<connection_id>/...`), which injects the credentials. The gateway works only from inside the Sprite. `GITHUB_BASE` / `GITHUB_TOKEN` and `SUPABASE_REST` / `SUPABASE_KEY` override it for local runs. Claude runs as headless Claude Code (`claude -p`, preinstalled on the Sprite) authenticated by `ANTHROPIC_TOKEN`, a `claude setup-token` token passed to the CLI as `CLAUDE_CODE_OAUTH_TOKEN` in its environment. Don't call the Messages API with that token (Anthropic refuses it, 429). Secrets live in the Sprite's `~/.sensei.env` (mode 600, also holding `SUPABASE_CONN`), loaded by `sensei/__init__.py` at import; `deploy.sh` copies only `ANTHROPIC_TOKEN` there over stdin. Never pass secrets via `--env` or command lines.

**Data path.**
- `sensei/store.py` is a tiny PostgREST client (`select`, `upsert`, `delete`, `request`, plus `in_list` for quoted `in.(...)` filters).
- The app never opens a Postgres connection. SQLAlchemy and Alembic are dev-time tools only.
- `sensei/db.py` defines the tables for Alembic. `migrations/versions/` holds the hand-written migrations. Each migration enables RLS on its tables (no policies, so only the connector's secret key can read them) and ends with `NOTIFY pgrst, 'reload schema'`.

**Fetching.**
- `sensei/watcher.py` lists merged PRs per watched repo, detects the Agent and owning Colleague (`detect()`: PR-body footer, then Co-Authored-By trailers, then known agent bots), and upserts `colleagues` and `deliverables`.
- `sync()` runs `fetch_new()` only when `is_due()` says the interval in the `settings` table has passed. It records `last_sync_at` and `last_sync_error` in Supabase.
- `sensei/scheduler.py` is a daemon thread started from the FastAPI lifespan. It ticks every 60 s and deliberately does **not** keep the Sprite awake: it catches up after a wake.
- `POST /api/sync?force=true` is the "Fetch now" button, throttled to once a minute.

**API → page.**
- `GET /api/state` is the single read the page needs: repos, Deliverables (summary and risks parsed from the PR body), colleagues, ideas, learners, mastery and this week's quiz points. It must stay read-only; the page never triggers GitHub fetches.
- `/api/settings` lists and changes watched repos and the fetch frequency. New repos must appear in `available_repos()`, the **public** repos the GitHub connector can see; private repos are never listed because the page is public.
- `/api/learners` joins by name.

**Page.**
- `sensei/ui.html` is one self-contained file: plain JS, Cytoscape from cdnjs, no build step.
- Layout: a people pane on the left, a chat with Sensei in the middle (briefing, graph, knowledge-gap chart, risks, leaderboard and quizzes are all chat cards), and your belt plus the leaderboard on the right.
- It shows only backend data; demo data was deliberately removed. Mastery decays when a newer Deliverable touches an idea.
- Neutral light/dark palette driven by CSS tokens on `:root`. The chart series colours were checked with a colour-blindness validator.

**Digests.** `sensei/digest.py` runs after each fetch: oldest undigested PR first, at most 10 per run, one `claude -p` run each (`sensei/claude.py`: no tools, `--json-schema`, `claude-haiku-5-5` by default, empty temp dir as cwd, prompt on stdin). Claude sees only the PR title, description, commit messages and file names, never code, plus the repo's known ideas and recent PRs. Only the digest is stored (the `body` column was dropped). Ideas are unique per `(repo, key)`; a PR that changes an idea retires that idea's older quiz questions. Temporary Claude errors don't count toward the 3-attempt cap. Claude's instructions are skills in `sensei/skills/` (also linked from `.claude/skills/`): `explain-change` is the digester's system prompt (loaded by `digest.skill()`, frontmatter stripped, since `claude -p` runs with no tools and can't load skills itself); `map-change` rides along in the same prompt and fills `deliverables.map` (parts by layer, labelled edges, Before/After flows), cleaned by `digest.clean_map()` and drawn by `mapCard()` in the page. `grade-explanation` grades explain-back answers (`sensei/quiz.py`). Edit the skill, not a string in code.

**Quiz.** `GET /api/quiz` picks up to 5 current (not retired) questions for one Factory, ideas the learner doesn't know or that changed since first, one multiple-choice per idea plus at most one explain-back, and never sends answers. `POST /api/answers` grades on the server, records `quiz_answers`, and on a correct answer upserts `mastery`; points only for the first correct answer per question. Explain-back grading is rate-limited per learner in memory. Tests never call Claude: an autouse fixture in `tests/conftest.py` makes any real call fail.

## Testing notes

`tests/conftest.py` provides `db` (a `FakeStore` emulating the PostgREST filters, upserts and the repo→deliverables cascade the code uses) and `github` (path→response map; `merged_pr()` builds a PR's responses). Extend the fake when the code starts using a new PostgREST feature. `TestClient` is created without `with`, so the scheduler thread does not start in tests.

For UI checks, headless Chrome's minimum window width is 500 px; a smaller `--window-size` crops rather than reflows.

## Workflow

Branch from `develop`, open PRs into `develop` using the PR template (no Jira for this repo), and release `develop` → `master` (default branch). GitHub Actions can't run on this account (billing lock), so don't rely on workflows.
