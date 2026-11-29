# Demo repos and Agent-authorship signals

Ticket: `.scratch/sensei-mvp/issues/01-demo-repos-and-agent-signals.md`
Gathered 2026-11-28 with `gh api graphql` (last ≤300 merged PRs per repo, filtered to `mergedAt >= 2026-10-29`), classifying each PR by body, last 3 commit messages, author type and head branch. "Owners" = distinct human PR authors (bot accounts excluded) with at least one Agent-signalled Deliverable.

## Recommendation

| Rank | Repo | Merged (30d) | Agent-signalled | Human owners | Owners with ≥5 | Agents seen | Median body length |
|---|---|---|---|---|---|---|---|
| 1 | [PostHog/posthog-js](https://github.com/PostHog/posthog-js) | 292 | 145 (133 Claude, 2 Codex, 10 bot) | 26 | 8 | Claude, Codex | ~3.3k chars |
| 2 | [getsentry/sentry-javascript](https://github.com/getsentry/sentry-javascript) | 300 (capped) | 247 | 13 (+ `sentry-junior` bot, 97 PRs) | 4 | Claude, Codex, Cursor | ~0.6k chars |
| 3 | [microsoft/aspire](https://github.com/microsoft/aspire) (was dotnet/aspire) | 176 | 169 | 19 | 8 | Copilot | ~3.4k chars |

1. **PostHog/posthog-js**: the best primary demo. Many Colleagues, a single dominant, unambiguous signal (`🤖 Generated with [Claude Code]` in 126 bodies, `Co-Authored-By: Claude` in 103), and long structured descriptions that include Risks ("No device run. The iOS plugin change was only syntax-checked"). That maps straight onto the Decision/Risk extraction. Top owners: turnipdabeets 28, eli-r-ph 28, DanielVisca 18, gewenyu99 9, andehen 6, Silthus 6, lucasheriques 5, srednoff888-art 5. Examples: [#5932](https://github.com/PostHog/posthog-js/pull/5932), [#5922](https://github.com/PostHog/posthog-js/pull/5922). For a smaller second slice of the same team, see [PostHog/posthog-python](https://github.com/PostHog/posthog-python) (134 merged, 79 agent, 15 owners, eli-r-ph 26).
2. **getsentry/sentry-javascript**: the best **multi-Agent** demo. One Colleague's Factory mixes Claude and Codex trailers (95 Claude, 56 Codex, 3 Cursor). Owners: nicohrubec 42, chargome 28, JPeer264 24, andreiborza 24. Descriptions are shorter. The `sentry-junior` GitHub App authors 97 merged PRs. The human `mergedBy` (mydea 65, isaacs 13) is the only owner hint available for those. Examples: [#26768](https://github.com/getsentry/sentry-javascript/pull/26768) (Claude + Codex trailers in commits), [#26904](https://github.com/getsentry/sentry-javascript/pull/26904) (sentry-junior).
3. **microsoft/aspire**: the Copilot demo (C#). 157 PRs carry `Co-authored-by: Copilot App <223556219+Copilot@users.noreply.github.com>`, with long PR bodies that open with `<!-- copilot-assessment:v1 -->`. Owners: JamesNK 49, radical 22, mitchdenny 9, davidfowl 9, eerhardt 8, maddymontaquila 8. Example: [#22766](https://github.com/microsoft/aspire/pull/22766).

**Rejected:** oven-sh/bun (229 `claude/` branches, but dylan-conway owns 197, so effectively one owner), openai/codex (every PR is authored by the `copyberry` bot), sst/opencode (only bots), vercel/ai (mostly gr2m plus github-actions), sentry-python and sentry-cocoa (agent work is mostly `sentry-junior`), cline, langchainjs, python-sdk, claude-agent-sdk-python (few owners). A global search for `"Generated with Claude Code"` mostly turns up single-developer hobby repos, so it doesn't work for discovery. Start from known team repos instead.

## Detection signals, ranked by reliability

1. **PR body footer `Generated with [Claude Code]`** (regex `Generated with \[?Claude Code`). Claude Code writes it by default, it almost never shows up by accident, and it identifies the Agent as Claude. Owner = PR author. Many teams strip it, though (sentry-javascript has 5 vs 95 trailers), so treat it as sufficient but not necessary.
2. **Commit `Co-Authored-By:` trailers** (check commits, not just the body; squash merges keep them in the merge commit message). Each format identifies its Agent:
   - Claude: `Co-Authored-By: Claude <model> <noreply@anthropic.com>`
   - Codex: `Co-Authored-By: OpenAI/ChatGPT … <codex@openai.com>`
   - Copilot agent/CLI: `Co-authored-by: Copilot App <…+Copilot@users.noreply.github.com>`. Caveat: accepting a Copilot code-review suggestion in the GitHub UI also adds a Copilot co-author, so for Copilot alone, also require ≥1 other Copilot signal or a non-trivial share of commits.
   - Cursor: `Co-authored-by: Cursor Agent <cursoragent@cursor.com>`

   Owner = PR author.
3. **Bot/App author** (`author.__typename == "Bot"` / `app/<name>`, e.g. `copilot-swe-agent` with ~17.6k merged PRs on GitHub in the last 30 days and `devin-ai-integration` with ~40.5k, plus org-custom agents such as `sentry-junior`, `aspire-repo-bot`, `opencode-agent`, `copyberry`). This is definitive for "not human", but you need an allowlist to separate coding Agents from dependabot, renovate, github-actions and localization bots. The owner is **not** the author: use the human who assigned or requested the agent (issue assignee or the comment that triggered it), falling back to `mergedBy` or the first human reviewer.
4. **Head-branch prefix** (`claude/`, `codex/`, `copilot/`, `cursor/`, `devin/`). This is supporting evidence only. Tools use it inconsistently: bun's `claude/` branches are pushed by humans, aspire's Copilot PRs use no `copilot/` prefix at all, and humans pick these names by hand. Agent = the prefix. Owner = PR author.
5. **Body markers** (`<!-- copilot-assessment:v1 -->`, `chatgpt.com/codex` task links, "Devin run" links). These are repo- or tool-specific, so they're good tie-breakers but not general rules.

**Suggested rule:** a Deliverable is Agent-authored if (1) or (2) matches, or (3) matches an allowlisted coding-agent App. Agent = the first signal that names one, checked in rank order. A PR with several Agents keeps all of them. Owning Colleague = the PR author if human, otherwise the human requester or `mergedBy`.

## Method / reproduce

The classifier script was a throwaway in the session scratchpad. Core query: `repository{pullRequests(states:MERGED,first:100,orderBy:{field:UPDATED_AT,direction:DESC}){nodes{url title body mergedAt headRefName author{login __typename} mergedBy{login} commits(last:3){nodes{commit{message}}}}}}`, 3 pages, filtered to `mergedAt >= 2026-10-29`. Note: the GitHub search API hits secondary rate limits quickly, so prefer GraphQL per repo. sentry-javascript hit the 300-PR cap, so its counts are a lower bound.
