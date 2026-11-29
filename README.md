<div align="center">

# 🥋 Sensei

### Keep up with what your teammates' AI agents ship.

Your colleagues' coding agents merge pull requests faster than anyone can read them.<br/>
Sensei reads each one, explains it in plain words, **draws what changed**, and **quizzes you** until you understand it.

**[▶ Try it live](https://sensei-blv2m.sprites.app)** · [How it works](#how-it-works) · [Hacksgiving checklist](#hacksgiving-checklist)

[![Hacksgiving 2026](https://img.shields.io/badge/Fly.io-Hacksgiving%202026-7b3be2?style=for-the-badge)](https://fly.io/hacksgiving/)
[![Runs on a Sprite](https://img.shields.io/badge/runs%20on-a%20Fly%20Sprite-24185b?style=for-the-badge)](https://fly.io/sprites)
[![Connectors](https://img.shields.io/badge/connectors-GitHub%20%2B%20Supabase-2f8a50?style=for-the-badge)](#hacksgiving-checklist)
[![Claude Haiku 5.5](https://img.shields.io/badge/Claude-Haiku%205.5-c46a4a?style=for-the-badge)](#skills)

</div>

<p align="center"><b>🎬 2-minute demo</b>, recorded on the live app</p>

https://github.com/user-attachments/assets/ca465aa3-9636-4f9d-a1f9-28e1d0918e92

---

## 🤔 The problem

Developers now drive **agent factories**: Claude, Codex, Cursor and Copilot write the pull requests and a human merges them. The code ships faster than the team can follow it. A week later you're asked to extend something you've never seen, built by an agent you didn't drive, for reasons buried in a PR description you never opened.

**Sensei is a teacher for that knowledge.** It watches your team's repos, digests every merged PR, and helps you prove you understand what your colleagues' agents built.

<a id="hacksgiving-checklist"></a>
## 🏁 Hacksgiving 2026 checklist

| Rule | How Sensei meets it |
|---|---|
| **Runs on a Sprite** | The whole app (FastAPI backend, scheduler, page) runs as a service on the Fly.io Sprite `sensei`, served at **https://sensei-blv2m.sprites.app**. Digests run with **Claude Code**, which comes preinstalled on every Sprite. |
| **Uses at least one Sprites connector** | **Two.** The **GitHub connector** (OAuth) lists your repos and reads merged pull requests. The **Supabase connector** (secret key) stores everything in Postgres. Neither credential ever touches the code or the Sprite's disk: the gateway injects them. |
| **Built during Hacksgiving week** | The repo was created on Nov 26 with an empty README; all of Sensei was built on Nov 28–29, as the commit history shows. |

<p align="center"><img src="docs/sensei-change-map.gif" alt="A change map in Sensei: the Before and After of a pull request, with a flow played step by step" width="640"></p>

## ✨ What you can do

| | |
|---|---|
| **📰 Catch up** | A briefing of what landed since you last looked: each change's summary, the ideas it introduced or changed, and its risks with severity. |
| **🗺️ See what changed** | Each PR gets a **change map**: the parts it touched by layer, labelled connections, and a **Before / After** you can toggle. Press **Play** to step through a flow ("open an expired link") and watch the path change. |
| **🎯 Quiz yourself** | Questions written from each PR's decisions and risks: *why*, *how it connects*, *what could go wrong*, and one **explain it back** in your own words, graded by Claude against the key points. Grading happens on the server. |
| **🥋 Earn belts** | Your understanding of each colleague's factory is a belt, from white to black. When a newer PR changes an idea you learned, it goes stale until you relearn it, so belts track **keeping up**, not just reading once. |
| **📉 See your gap** | A chart of ideas shipped against ideas you understand, plus how fast changes land each day. |
| **🏆 Leaderboard** | Points per week and understanding per factory, for everyone on the team. A question only scores the first time you get it right. |
| **🕸️ Change graph** | Colleagues, the changes they shipped, the files those touched and the ideas that tie their work together. |
| **⚙️ Settings** | Pick the repos to watch from a dropdown of what your GitHub connector can see, and choose how often Sensei fetches: every 15 minutes, hour, 6 hours or day. |

Everything happens in **one chat page**: colleagues on the left, Sensei in the middle, your belt and the leaderboard on the right. Light and dark mode.

<a id="how-it-works"></a>
## ⚙️ How it works

```mermaid
flowchart LR
    S[Scheduler<br/>every minute] -->|fetch if due| GH[(GitHub<br/>merged PRs)]
    GH -->|GitHub connector| W[Watcher<br/>detect agent + owner]
    W -->|Supabase connector| DB[(Supabase<br/>Postgres)]
    DB --> D[Digester]
    D -->|PR text only, never code| C[Claude Code<br/>claude -p · Haiku 5.5]
    C -->|structured JSON| D
    D -->|digest only| DB
    DB --> UI[Chat page<br/>briefing · maps · quiz · belts]
```

1. **Fetch.** A scheduler inside the backend checks every minute and fetches when your chosen interval is due. Merged PRs come in through the **GitHub connector**.
2. **Detect.** A PR counts as agent-written from its `Generated with Claude Code` footer, a `Co-Authored-By` trailer (Claude, Codex, Cursor, Copilot) or a known agent bot. Its owner is the human who opened it.
3. **Digest.** For each new PR, oldest first, Sensei runs **Claude Code headless** (`claude -p`) with Claude Haiku 5.5. Claude reads only the PR's title, description, commit messages and file names, **never the code**, plus the ideas the repo already knows. It returns a summary, ideas (concepts and decisions), risks, links to earlier PRs, quiz questions and a change map as structured JSON.
4. **Store the digest only.** The raw PR text is never kept. Ideas are reused per repo: a later PR that alters an idea is recorded as *changing* it, which retires that idea's old questions and makes earlier mastery stale.
5. **Learn.** The page reads everything from one `/api/state` call. Answers are graded by `/api/answers`, which records points and mastery.

<a id="skills"></a>
## 🧠 The skills Sensei uses

Claude's instructions are plain [Claude Code skills](sensei/skills), versioned with the code:

| Skill | What it teaches Claude |
|---|---|
| [`explain-change`](sensei/skills/explain-change/SKILL.md) | Explain a PR in plain words about what it does today. Reuse known ideas before creating new ones. Write each note as a chain line (`→ + = ≠ ✓ ✗`). Name each risk's consequence, and write quiz questions that test understanding. |
| [`map-change`](sensei/skills/map-change/SKILL.md) | Draw the PR as a small map: parts by layer, labelled edges, 1–3 flows step by step, and a Before/After with the same flows when behaviour changes. |
| [`grade-explanation`](sensei/skills/grade-explanation/SKILL.md) | Grade an explain-back answer by meaning, not wording, and give feedback that names what was missed. |

## 🔒 Security and privacy

- **No code leaves the repo.** Claude sees PR text, commit messages and file names only.
- **Only digests are stored,** never the raw PR text.
- **No secrets in the app.** GitHub and Supabase credentials stay in the Sprites gateway. The Claude Code token lives only in `~/.sensei.env` on the Sprite (mode 600), and reaches `claude -p` through its environment, never a command line.
- **Locked-down database.** Every table has row-level security with no policies, so only the connector's secret key can read it.
- **Safe on a public page.** Only public repos can be watched. "Fetch now" is limited to once a minute, explain-back grading is rate-limited per learner, and repeat answers don't earn points.

## 🎬 Demo data

Two small public repos whose PRs were written by agents (Claude, Codex, Cursor):

- [ecsquare/sensei-demo-factory](https://github.com/ecsquare/sensei-demo-factory), a URL shortener. Its PRs build on each other: link expiry introduces a crash on old data, and the next PR fixes it.
- [ecsquare/sensei-demo-notes](https://github.com/ecsquare/sensei-demo-notes), a notes API with size limits, unguessable ids and deletion.

Add any public repo your GitHub connector can see from **Settings**.

## 🛠️ Stack

| Layer | Choice |
|---|---|
| Runtime | A [Fly.io Sprite](https://fly.io/sprites), a hardware-isolated Linux computer that sleeps when idle |
| Backend | FastAPI on uvicorn, with an in-process scheduler |
| Data | Supabase Postgres via the Sprites **Supabase connector** (PostgREST); schema with **Alembic** |
| Source | GitHub via the Sprites **GitHub connector** |
| AI | **Claude Code** headless (`claude -p`), Claude Haiku 5.5, structured output |
| Page | One HTML file: plain JS, Cytoscape for the graph and maps |
| Tests | 95 offline pytest tests; GitHub, Supabase and Claude are faked |

## 🧑‍💻 Run it yourself

```sh
uv venv -p 3.13 .venv && uv pip install -p .venv/bin/python -r requirements-dev.txt
.venv/bin/python -m pytest -q        # offline: GitHub, Supabase and Claude are faked in tests/
cp .env.example .env                  # DATABASE_URL for Alembic, ANTHROPIC_TOKEN from `claude setup-token`
```

**Database.** Apply the schema from your machine, then check the models match it:

```sh
set -a; . ./.env; set +a
.venv/bin/alembic upgrade head
.venv/bin/alembic check
```

**Run locally** against Supabase and GitHub directly:

```sh
SUPABASE_REST=https://<ref>.supabase.co/rest/v1 SUPABASE_KEY=<sb_secret_...> \
GITHUB_BASE=https://api.github.com GITHUB_TOKEN=$(gh auth token) \
.venv/bin/uvicorn sensei.app:app --reload --port 8765
```

**Deploy** with `./deploy.sh`. It migrates Supabase first and stops if that fails. Then it copies the code, sends only `ANTHROPIC_TOKEN` to `~/.sensei.env` on the Sprite over stdin, and restarts the service.

## ✅ Status

- [x] Watches repos through the GitHub connector on a schedule you choose
- [x] Digests every merged PR with Claude Code on the Sprite
- [x] Change maps with Before/After and playable flows
- [x] Quiz with server-side grading, belts that go stale, leaderboard
- [x] Deployed on a Sprite, data in Supabase through the connector

The vocabulary is defined in [`GLOSSARY.md`](GLOSSARY.md). Planning and decisions are in [`.scratch/sensei-mvp/map.md`](.scratch/sensei-mvp/map.md).

---

<div align="center">
<sub>Built with Claude Code on Fly.io Sprites · Hacksgiving 2026</sub>
</div>
