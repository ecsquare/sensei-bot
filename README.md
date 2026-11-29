<div align="center">

# 🥋 Sensei

### Keep up with what your teammates' AI agents ship.

Sensei distills your team's agent-written pull requests into a **living change graph**,<br/>
lets you **ask it anything**, and **quizzes you** until you actually understand your colleagues' work.

[![Hacksgiving 2026](https://img.shields.io/badge/Fly.io-Hacksgiving%202026-7b3be2?style=for-the-badge)](https://fly.io/hacksgiving/)
[![Runs on Sprites](https://img.shields.io/badge/runs%20on-Fly%20Sprites-24185b?style=for-the-badge)](https://fly.io/sprites)
[![Claude](https://img.shields.io/badge/powered%20by-Claude-d97757?style=for-the-badge)](https://www.anthropic.com/claude)
[![Status](https://img.shields.io/badge/status-building-f5a623?style=for-the-badge)](#-status)

</div>

---

## 🤔 The problem

Your colleagues no longer write every line themselves. Claude, Codex, Copilot and Cursor open PRs all day, and each developer runs their own **agent factory**.

The code ships faster than anyone can read it. A week later you're asked to extend a feature you've never seen, built by an agent you didn't drive, for reasons that live in a PR description you never opened.

**Sensei is your teacher for that knowledge.**

## ✨ What it does

<table>
<tr>
<td width="33%" valign="top">

### 🕸️ Explore
An interactive **change graph** of who shipped what, with which agent, touching which components, and introducing which concepts and decisions. You can scrub through time and filter by colleague or agent.

</td>
<td width="33%" valign="top">

### 💬 Ask
*"What did Ali's agents change in auth this week?"*<br/>
*"Why do webhooks retry 5 times?"*<br/>
Answers come from the graph and every claim cites the PR it comes from.

</td>
<td width="33%" valign="top">

### 🎯 Master
Take a **quiz** on a colleague's factory: *why* questions, *how-it-connects* questions, *what's-risky* questions, plus one explain-it-back. The nodes you've mastered **glow** on the graph, and they fade when a newer PR changes them.

</td>
</tr>
</table>

## ⚙️ How it works

```mermaid
flowchart LR
    GH[(GitHub<br/>merged PRs)] -->|GitHub connector| F[1 · Fetch]
    F --> D[2 · Detect agent<br/>& owner]
    D --> X[3 · Distill<br/>1 LLM call per PR]
    X -->|Anthropic connector| G[(Change graph<br/>SQLite)]
    G --> UI[🕸️ Explore]
    G --> Q[💬 Ask]
    G --> M[🎯 Quiz & Mastery]
```

1. **Fetch.** Merged PRs, their commits and their diffs come in through the Sprites **GitHub connector**. Fetching is incremental, so only new work is processed.
2. **Detect.** A PR counts as agent-authored if it has the `Generated with Claude Code` footer, a `Co-Authored-By` trailer from Claude, Codex, Cursor or Copilot, or a known coding-agent bot as its author. The colleague who owns it is the human PR author.
3. **Distill.** One Claude call per PR, through the Sprites **Anthropic connector**, extracts a summary, intent, components, concepts, decisions, risks and quiz items as JSON. Shared concepts and components link PRs from different colleagues together.
4. **Learn.** Explore, ask and get quizzed, all from a single page served by the Sprite.

## 🧩 The vocabulary

| Term | Meaning |
|---|---|
| **Colleague** | A developer on your team who drives coding agents |
| **Factory** | One colleague's agents plus everything they ship, across repos |
| **Deliverable** | One unit a factory ships, usually a merged PR |
| **Change graph** | Colleagues → Agents → Deliverables → Components · Concepts · Decisions · Risks |
| **Mastery** | The share of a factory's concepts and decisions you've proven you understand |

Full definitions are in [`GLOSSARY.md`](GLOSSARY.md).

## 🆚 Why not just a code graph?

Tools like [Understand-Anything](https://github.com/Egonex-AI/Understand-Anything) map **the code as it is**. Sensei maps **what changed, who changed it, which agent wrote it, and why**, over time and per colleague. It's about keeping up with your team, not just reading a codebase.

## 🎬 Demo data

The demo runs on [**PostHog/posthog-js**](https://github.com/PostHog/posthog-js). In the last 30 days, 145 of its merged PRs were agent-written, shipped by 26 developers. [getsentry/sentry-javascript](https://github.com/getsentry/sentry-javascript) is a second demo with Claude, Codex and Cursor side by side.

## 🛠️ Stack

- **Runtime:** a [Fly.io Sprite](https://fly.io/sprites), a hardware-isolated Linux computer that sleeps when idle and wakes on request.
- **Connectors:** GitHub and Anthropic through the Sprites API gateway, so no secrets are stored in the code.
- **Server:** FastAPI, with Supabase Postgres reached through the Sprites Supabase connector and the schema managed by Alembic migrations.
- **UI:** a single HTML page with a graph view.

## 🧑‍💻 Development

```sh
uv venv -p 3.13 .venv && uv pip install -p .venv/bin/python -r requirements-dev.txt
.venv/bin/python -m pytest -q        # offline: GitHub and Supabase are faked in tests/conftest.py
```

**Database.** Supabase Postgres. The app reads and writes tables through the Sprites **Supabase connector** (PostgREST), so no database secret lives on the Sprite. The schema is managed with **Alembic**, run from your machine:

```sh
echo 'DATABASE_URL=postgresql+psycopg://postgres.<ref>:<password>@aws-0-<region>.pooler.supabase.com:5432/postgres' > .env
set -a; . ./.env; set +a
.venv/bin/alembic upgrade head      # apply migrations
.venv/bin/alembic check             # models in sensei/db.py match the migrations
```

Every table has row-level security on with no policies, so only the connector's secret key can read it.

**Run locally** against Supabase directly:

```sh
SUPABASE_REST=https://<ref>.supabase.co/rest/v1 SUPABASE_KEY=<sb_secret_...> \
GITHUB_BASE=https://api.github.com GITHUB_TOKEN=$(gh auth token) \
.venv/bin/uvicorn sensei.app:app --reload --port 8765
```

**Fetching.** A scheduler inside the backend checks once a minute and fetches new merges when the frequency chosen in Settings is due. It doesn't keep the Sprite awake; it catches up when the Sprite wakes.

**Deploy** to the Sprite with `./deploy.sh`. It migrates Supabase first, then copies only `ANTHROPIC_TOKEN` from your `.env` to `~/.sensei.env` on the Sprite (mode 600) over stdin; the app loads that file at startup. Copy `.env.example` to `.env` to start.

## 🚧 Status

Sensei is being built for [Fly.io Hacksgiving 2026](https://fly.io/hacksgiving/) (Nov 23–29).

- [x] Research: demo repos, agent-detection signals, Sprites gateway
- [ ] Distill pipeline and change graph
- [ ] Graph interface with Ask
- [ ] Quiz and Mastery
- [ ] Deployed on a Sprite, and the demo published

Planning lives in [`.scratch/sensei-mvp/map.md`](.scratch/sensei-mvp/map.md).

---

<div align="center">
<sub>Built with Claude Code on Fly.io Sprites · Hacksgiving 2026</sub>
</div>
