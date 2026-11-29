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

Follow one merged pull request from GitHub to your belt.

```mermaid
flowchart LR
    S["Scheduler<br/>ticks every minute"] -->|"fetch when your<br/>interval is due"| GH[("GitHub<br/>merged PRs")]
    GH -->|GitHub connector| W["Watcher<br/>who and which agent"]
    W -->|Supabase connector| DB[("Supabase<br/>Postgres")]
    DB -->|"oldest undigested PR first"| D[Digester]
    D -->|"PR text + known ideas<br/>never code"| C["Claude Code on the Sprite<br/>claude -p · Haiku 5.5<br/>explain-change + map-change"]
    C -->|"digest JSON<br/>checked against a schema"| D
    D -->|"digest only"| DB
    DB -->|"/api/state"| UI["Chat page<br/>briefing · maps · quiz · belts"]
    UI -->|"/api/answers"| G["Grader<br/>grade-explanation"]
    G -->|"points + mastery"| DB
```

### 1. Fetch on your schedule

A scheduler thread inside the backend ticks once a minute. It fetches from GitHub only when the interval you chose in **Settings** has passed (every 15 minutes, hour, 6 hours or day), and the last fetch time lives in Supabase. The Sprite is allowed to sleep: nothing runs while it sleeps, and the first tick after it wakes catches up. Opening the page never fetches; **Fetch now** in Settings does, at most once a minute.

### 2. Recognise agent work

For each merged PR, the watcher reads its commits and changed files through the **GitHub connector**. It decides which agent wrote it from, in this order:
1. the PR description's `Generated with Claude Code` footer
2. a `Co-Authored-By` trailer naming Claude, Codex, Cursor or Copilot
3. a known coding-agent bot as the author

The human who opened the PR is the colleague whose **factory** it belongs to. Only the PR's metadata is stored at this point: title, link, author, agent, date, line counts and file names.

### 3. Digest it with Claude Code

On every tick, the digester takes up to 10 PRs that have no digest yet, **oldest first**, so ideas build up in the order they shipped. For each one:

- It re-reads the PR from GitHub: title, description, commit messages and the names of the changed files. **Never the code or the diff.**
- It adds what Sensei already knows about that repo: the ideas it has seen (key, kind, name) and the 30 most recent PRs.
- It runs **Claude Code headless on the Sprite**:
  `claude -p --model claude-haiku-5-5 --tools "" --json-schema <digest schema> --system-prompt <explain-change + map-change>`
  - The PR text goes in on stdin, and the run happens in an empty temporary folder, so no project files are picked up.
  - Tools are off: Claude only reads and answers.
  - `--json-schema` forces the answer into the digest's exact shape.
  - The setup token reaches the CLI through its environment, never a command line.
- Claude returns a summary, the PR's intent, 1–4 **ideas**, **risks** with a severity, **links** to earlier PRs, quiz **questions** and a **change map**. Haiku takes about 10 to 30 seconds per PR.

If Claude is rate-limited or unreachable, the PR stays queued, the attempt doesn't count, and the run stops so the API isn't hammered. Any other failure counts, and after 3 attempts the PR is marked "couldn't be read".

### 4. Store the digest, and only the digest

- **Ideas belong to a repo.** When Claude reuses a known key (`link-expiry`), the PR is recorded as having *introduced*, *changed* or merely *used* that idea, instead of creating a duplicate.
- **A change makes knowledge stale.** When a PR *changes* an idea, that idea's older quiz questions are retired, and anyone who learned it before must relearn it to keep their belt.
- **Broken output is dropped, not stored:** malformed questions, and map edges or flow steps that point at parts that don't exist.
- **The raw PR text is thrown away** once the digest is saved.

### 5. Learn, and prove it

- The page loads everything from one read-only call, `/api/state`.
- `/api/quiz` picks up to 5 current questions for one factory, putting ideas you don't know yet, or that changed since you learned them, first. Answers never reach the browser.
- `/api/answers` grades on the server:
  - Multiple choice is compared with the stored answer.
  - An explain-back answer goes back to Claude Code with the **grade-explanation** skill.
  - A right answer records your mastery of that idea with a timestamp. Points are awarded only the first time you get a question right.
- **Belts** are your share of a factory's ideas that you know and that haven't changed since you learned them.

<a id="skills"></a>
## 🧠 The skills Sensei uses

Everything Claude does in Sensei is guided by three [Claude Code skills](sensei/skills). Each is an ordinary `SKILL.md`, versioned with the code, and also linked from `.claude/skills/` so Claude Code finds them when you work on Sensei itself.

**How they're used.** The digester runs `claude -p` with no tools, so Claude can't load a skill on demand. Instead, Sensei reads each `SKILL.md`, strips its front matter and passes the text as Claude's system prompt. A digest uses `explain-change` followed by `map-change`; grading an answer uses `grade-explanation`. **To change how Sensei explains, draws or grades, edit the skill, not the code.** Then deploy and, if you want, re-digest.

### `explain-change`: what a teammate must understand

[Read the skill](sensei/skills/explain-change/SKILL.md). It sets the voice and the rules for each part of a digest:

- **Behaviour, not names.** Say what the change does today ("links stop resolving after their TTL"), not what its classes are called. Work only from what's written; never invent a mechanism.
- **Ideas** are 1 to 4 **concepts** (something in the domain) or **decisions** (a choice, with the reason the text gives). Known ideas are reused by key before new ones are made.
- **Chain lines** make notes scannable:

  | Mark | Means | Example |
  |---|---|---|
  | `→` | leads to | `?ttl=3600 → link expires in an hour` |
  | `+` | and | `stored per link + capped at 30 days` |
  | `=` | same as | `expired = unknown to the client` |
  | `≠` | differs from | `{url, expires} ≠ plain string from #1` |
  | `✓` / `✗` | works / breaks | `plain-string entries → crash ✗` |

- **Risks** name the consequence, not just the gap, with a severity: high when users or data are hit, medium when degraded or unverified, low for slow growth.
- **Quiz questions** test understanding, never recall: *why*, *how it connects* and *what could go wrong*, with three plausible wrong answers, plus at most one explain-back with 2 to 4 key points.

What it produced for [factory #2, *Add optional link expiry*](https://github.com/ecsquare/sensei-demo-factory/pull/2):

> **Summary:** Links can now expire after a chosen number of seconds, set with `?ttl=` on POST and capped at 30 days, so temporary links stop working on their own. Expired links return 404, the same as unknown codes, and links without a ttl never expire.
>
> **Decision:** *TTL capped at 30 days*. Why: a typo like `ttl=99999999` would create a near-permanent link that looks temporary.
>
> **Risk (high):** Existing `links.json` entries saved by #1 are plain strings. The description says they will crash the redirect handler unless migrated or read tolerantly.

### `map-change`: draw what changed

[Read the skill](sensei/skills/map-change/SKILL.md). It is inspired by visual-explanation and diagramming practice: a map earns its place only if it shows the mechanism.

- **Pick the kind.** A change in behaviour gets a **Before and After** with the same flows on both sides, even when only one file changed. New features get an *After* only. Docs-only changes get no map.
- **Parts by layer:** interface, logic, data and external, 3 to 8 parts, each marked new, changed, removed or the same.
- **Every edge is labelled** with what passes along it: `writes code → {url, expires}`, `returns 404`.
- **1 to 3 flows,** played step by step, with each step's note written as a chain line.
- **A side-by-side text version,** for readers who don't open the map.

For the same PR, flow *Open a link*:

```
BEFORE                                AFTER
GET /code → look up url               GET /code → look up entry
→ redirect to url                     entry found + expires in the past
                                      → 404 = same as unknown code
```

### `grade-explanation`: judge understanding, not wording

[Read the skill](sensei/skills/grade-explanation/SKILL.md). An explain-back answer is right when it covers at least half of the key points, in any words, and contradicts none of them. Spelling and length don't matter. The feedback says what you got, then states the most important missing point as a fact, not a hint. For example:

> Your answer doesn't say why counting stopped working, so there's nothing specific to credit yet. What you missed: the old ids were sequential, so counting reached every note, while the new random 64-bit ids can't be counted through, so only someone holding a note's id can read that note.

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
