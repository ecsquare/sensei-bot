# Demo repos and agent-authorship signals

Type: research
Status: resolved
Blocked by:
Parent: ../map.md

## Question

Which 1–3 **public GitHub repos** make the best Sensei demo: several distinct human Colleagues each shipping many Agent-authored Deliverables (merged PRs) in the last ~30 days, with meaningful PR descriptions? And which **signals** reliably mark a Deliverable as Agent-authored and identify the Agent and the owning Colleague? Candidates: `Co-Authored-By: Claude` / Codex / Copilot trailers, "Generated with Claude Code" in PR bodies, `[bot]` authors (copilot-swe-agent, devin-ai-integration, codex), and branch prefixes (`claude/`, `codex/`, `copilot/`). Owner = the PR author or the person who requested the agent.

## Answer

Full notes: branch `research/demo-repos`, file `research/demo-repos.md` (throwaway, never merged). Counts cover merged PRs from 2026-10-29 to 11-28.

- **Main demo: `PostHog/posthog-js`.** 292 merged PRs, 145 Agent-authored (133 Claude, 2 Codex), from 26 human Colleagues, 8 of them with 5 or more (turnipdabeets 28, eli-r-ph 28, DanielVisca 18). PR bodies are rich (median about 3.3k chars) and often list Risks. Examples: #5932, #5922.
- **Multi-Agent extra: `getsentry/sentry-javascript`.** 247 of 300 Agent-signalled (95 Claude, 56 Codex, 3 Cursor) from 13 Colleagues, but short bodies, and the `sentry-junior` bot PRs have only the merger as owner.
- Copilot demo if needed: `microsoft/aspire`. Rejected: bun, openai/codex, opencode, vercel/ai (one owner, or bots only).

**Detection rule:** a Deliverable counts as Agent-authored if (1) the PR body has "Generated with [Claude Code]", or (2) a commit has a Co-Authored-By trailer (Claude `noreply@anthropic.com`, Codex `codex@openai.com`, Cursor `cursoragent@cursor.com`, Copilot `+Copilot@users.noreply.github.com`; a Copilot trailer alone needs corroboration), or (3) the PR author is a known coding-agent bot (`copilot-swe-agent`, `devin-ai-integration`, custom ones), never dependabot/renovate. Branch prefixes are ignored (unreliable). The Agent is the first signal that names one. The Colleague is the human PR author, else the requester, else the merger.
