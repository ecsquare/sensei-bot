# Sensei MVP (Hacksgiving 2026)

Label: wayfinder:map

## Destination

A build-ready `spec.md` for the Sensei MVP, clear by **Sun Nov 29, ~10:00 UTC**, so build, deploy, demo video and the form submission fit before **11:59 PM PST Sun Nov 29 (= 08:59 CET Mon Nov 30)**.

## Notes

- Hackathon rules: https://fly.io/hacksgiving/. Must be an agent that **runs on a Fly.io Sprite** and **uses at least one Sprites connector**. Built during Nov 23–29. Submit via Google Form: code link, demo posted on X/Bluesky/LinkedIn/Reddit tagging @flydotio, short description.
- Connectors are HTTP gateways: `https://api.sprites.dev/v1/gateway/<provider>/<conn_id>/<path>`, no auth header, only work from inside a Sprite. The Sprite serves `https://<name>-<org>.sprites.app` on port 8080; there is no built-in cron.
- Vocabulary: see `GLOSSARY.md` (Colleague, Factory, Agent, Deliverable, Change graph, Mastery…).
- Skills: `grilling` + `domain-modeling` for decisions, `prototype` for UI/extraction, `research` for facts.
- **Deadline override:** prefer the cheapest resolution that unblocks the build. The user delegated decisions on the Nov 28 charting session ("answer these by yourself"); resolve tickets with the recommended option unless a fact contradicts it.
- Ponytail: Python stdlib only on the server (http.server, sqlite3, urllib), one HTML page, CDN libs only for the graph view.

## Decisions so far

Made while charting (Nov 28, before tickets existed):

- Product: **Sensei**, a bot for keeping up with teammates' agent-written Deliverables; repo `ecsquare/sensei-bot`.
- Factory = one per Colleague, spanning repos; audience = a Learner catching up on teammates.
- Approach B: a small Python agent on a Sprite using the **GitHub** and **Anthropic** connectors. Pinecone, Slack and cron are stretch goals.
- Demo on **public GitHub** repos.
- Preprocessing ("distill"): fetch Deliverables → 1 LLM extraction per Deliverable (JSON) → link into a **change graph** (Colleague, Agent, Deliverable, Component, Concept, Decision, Risk) → SQLite. Incremental.
- Q&A answers from a subgraph plus Deliverable summaries, citing PR links. The Digest is a page view.
- Positioning: Understand-Anything graphs the *code*; Sensei graphs *what teammates' agents shipped, over time, per Colleague*.
- Gamification: a Quiz per Factory asks why/connection/risk questions, mostly multiple choice plus one LLM-graded **Explain-back**. **Mastery** is shown as an overlay on the graph and decays when a newer Deliverable changes a node. A name picker, no auth.
- [Sprites gateway mechanics for GitHub and Anthropic](issues/02-sprites-gateway-mechanics.md): the plan holds. Anthropic is a bring-your-own key, each connector needs an access policy, LLM calls must finish in under 60 s, and the distill job must hold a Sprite task (`/v1/tasks` heartbeat).
- [Demo repos and agent-authorship signals](issues/01-demo-repos-and-agent-signals.md): demo on **PostHog/posthog-js** (145 Agent-authored Deliverables, 26 Colleagues, rich PR bodies); **getsentry/sentry-javascript** as the multi-Agent extra. Detection uses the body footer, then commit trailers, then known agent bots. Branch prefixes are ignored.
- Demo repo changed (Nov 29): our own **[ecsquare/sensei-demo-factory](https://github.com/ecsquare/sensei-demo-factory)**, with real Claude-authored PRs that build on each other (expiry → legacy-data crash → fix). posthog-js stays the scale demo. Watcher live on the Sprite via the GitHub connector (on-demand polling, 20 s throttle).
- Interface (Nov 29, user feedback): **one chat-first page**. People on the left switch which Factory you're looking at, the chat with Sensei is in the middle (briefing, graph, quiz and leaderboard all appear as chat cards), and your belt, ideas and a **leaderboard** (this week / this factory) are on the right. Mastery is shown as dojo belts. Leaderboards moved into scope at the user's request. Demo data covers 5 Factories across 4 repos, merged with live watcher data.
- Backend (Nov 29): FastAPI on the Sprite; Supabase Postgres reached only through the Sprites **Supabase connector** (PostgREST); schema by **Alembic** run from a dev machine; every table has RLS on. The page reads everything from the backend (no demo data). Repos are picked from the GitHub connector's public repos (no admin token).
- Fetching (Nov 29): **periodic, not webhooks, no change alerts**. An **in-process scheduler** in the backend checks once a minute and fetches when the frequency set in Settings (15 min, 1 h, 6 h, 1 day) is due. It **does not keep the Sprite awake** (user decision): while asleep nothing runs, and it catches up within a minute of waking because the last fetch time lives in Supabase. GitHub Actions was dropped (account billing lock). A "Fetch now" button is limited to once a minute.
- Digest inputs (Nov 29): **no code**. Claude reads only the PR title, description, commit messages and changed file names (paths only), to keep token use low. Diffs can be added later if digests come out thin.
- Idea scope (Nov 29): **per repo**. `ideas.repo` plus `unique(repo, key)`; colleagues in one repo share ideas, and removing a repo removes its ideas.

## Not yet specified

- When Quiz items are generated and stored (during distill vs on demand), and how decay is computed. Hangs on the extraction shape (Distill extraction quality).
- Q&A retrieval details (keyword match + hop expansion depth, context budget). Hangs on how dense the real graph turns out.
- Demo storyline (which Colleague's Factory, which questions, which "aha"). Hangs on the chosen demo repos.
- How `spec.md` is assembled from the resolved tickets (the final step once the frontier is empty).

## Out of scope

- Streaks and XP.
- Real auth (GitHub login); onboarding-newcomer and manager-oversight audiences.
- Posting the Digest to Slack (post-MVP stretch). Webhooks and change alerts (the user ruled them out: Sensei is periodic).
- Whole-codebase structural graph (tree-sitter): Understand-Anything's territory.
- Pinecone semantic retrieval (post-MVP stretch).
