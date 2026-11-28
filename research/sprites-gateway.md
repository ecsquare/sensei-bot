# Sprites gateway mechanics for GitHub and Anthropic

Research for ticket `.scratch/sensei-mvp/issues/02-sprites-gateway-mechanics.md`. Checked 2026-11-28/29.
Each claim names its source in `[brackets]`. "Unverified" means no primary source states it; check it live on the Sprite.

Sources:
- [C] https://docs.fly.io/sprites/concepts/connectors
- [E] https://fly.io/sprites/ecosystem (connector entries)
- [LC] https://docs.fly.io/sprites/api/connectors/list-connectors.md
- [S] https://docs.fly.io/sprites/concepts/services.md
- [K] https://docs.fly.io/sprites/keeping-sprites-running.md
- [L] https://docs.fly.io/sprites/concepts/lifecycle.md
- [W] https://docs.fly.io/sprites/working-with-sprites
- [M] https://docs.fly.io/sprites/sprite-maintenance.md
- [CLI] https://docs.fly.io/sprites/cli/commands
- [AM] https://platform.claude.com/docs/en/about-claude/models/overview
- [AA] https://platform.claude.com/docs/en/api/messages
- [GP] https://docs.github.com/en/rest/pulls/pulls
- [GS] https://docs.github.com/en/rest/search/search
- [GR] https://docs.github.com/en/rest/using-the-rest-api/rate-limits-for-the-rest-api
- [F1] https://community.fly.io/t/sprites-anthropic-gateway-connector-post-v1-messages-hangs-then-resets-at-60-s/29095 (forum, user report)
- [F2] https://community.fly.io/t/sprites-connector-urls-seem-to-be-wrong/28335 (forum, staff answer)
- [OR] https://openrouter.ai/anthropic

## 1. Gateway basics

- URL shape: `https://api.sprites.dev/v1/gateway/<provider>/<connection_id>/<upstream path>` [C]. The old dashboard links on `gateway.sprites.dev/...` returned 404. Staff confirmed `api.sprites.dev/v1/gateway/*` is correct [F2].
- Auth: the Sprite sends **no** `Authorization` header. The gateway identifies the Sprite from Fly's request signature and attaches the stored credential [C]. Calls must come from a running Sprite. Calls from a laptop or CI get 401 [C].
- Find connection IDs from inside the Sprite: `curl -s https://api.sprites.dev/v1/gateway/list`. Configured providers include `gateway_base_url` and `usage_snippet`. Unconfigured providers include `setup_url` [C]. From outside, use `GET /v1/oauth/connections` with `Authorization: Bearer $SPRITES_TOKEN` [C][LC].
- Access policy: **deny by default**. A connector with no policy refuses every Sprite (403 "connection denies all sprites by default") [C]. Match by Sprite name prefix, Sprite labels (the Sprite must have all of them), or "Allow all sprites" [C]. `allowed_endpoints` and `blocked_endpoints` take trailing `*` wildcards. Block rules are checked first. Endpoint rules can only be set through the API: `PUT /v1/oauth/connections/<id>` with `{"access_policy": {...}}` [C]. If a path is rejected, the gateway returns 403 "endpoint not allowed" [C].
- **Timeout: 120 s.** No general gateway rule states it. The ecosystem page repeats it per connector ("Keep requests under the gateway's 120-second timeout" for Steel, Firecrawl and Linkup; "upstream timeout is 120 seconds" for Deepgram) [E]. Treat 120 s as a hard ceiling.
- **Observed 60 s resets on Anthropic:** on 2026-11-16, one user saw `POST /v1/messages` through the Anthropic connector reset after about 60 s, with and without streaming. Streams returned 200 and about 80 bytes, then stalled. `GET /v1/models` and `count_tokens` were fine. Staff found no platform issue. It has not recurred since Nov 16 [F1]. **Design for calls under 60 s**: modest `max_tokens`, one PR per call, and a retry.
- Gateway rate limits: none documented [C][LC]. Upstream limits apply (see GitHub below).

## 2. GitHub via gateway

- Connector auth: **OAuth**. "Access follows the authorizing user's permissions and granted OAuth scopes." You can re-authorize from the Scopes editor [E]. Private repos need the authorizing user's access and the repo scope.
- Base: `https://api.sprites.dev/v1/gateway/github/<conn_id>`, followed by the normal REST path [C] (example: `.../github/conn_gh789abc012/repos/acme/website/issues`).
- Headers you send: `Accept: application/vnd.github+json` and `X-GitHub-Api-Version: 2026-03-10` [GP]. Do not send `Authorization`.

Merged PRs since a date (pick one):
- **Search (filters on the server, recommended):**
  `GET <base>/search/issues?q=repo:OWNER/REPO+is:pr+is:merged+merged:>=2026-11-01&sort=updated&order=desc&per_page=100`
  `merged:>=YYYY-MM-DD` syntax: https://docs.github.com/en/search-github/searching-on-github/searching-issues-and-pull-requests. Limits: 30 req/min for search and at most 1,000 results per search [GS]. Items are issue-shaped. Use `number` for the calls below.
- **Pulls list (filter on the client):**
  `GET <base>/repos/OWNER/REPO/pulls?state=closed&sort=updated&direction=desc&per_page=100&page=N`
  This endpoint has **no `since` param**. Keep PRs where `merged_at != null` and `merged_at >= since`, and stop paging once `updated_at < since` [GP].

Per PR:
- Commits: `GET <base>/repos/OWNER/REPO/pulls/{n}/commits?per_page=100` returns at most 250 commits [GP].
- Files with patch: `GET <base>/repos/OWNER/REPO/pulls/{n}/files?per_page=100` returns at most 3,000 files. Each entry has optional `patch` (unified diff hunk, missing for binary or very large files), `filename`, `status`, `additions` and `deletions` [GP].
- Pagination: follow the `Link` header (`rel="next"`).

Rate limits [GR]: 5,000 req/h per user, shared with the user's other apps because this is an OAuth user token. Secondary limits: 100 concurrent requests and 900 points/min (GET = 1). Read the `x-ratelimit-remaining` and `x-ratelimit-reset` headers. Unverified: whether the gateway passes these headers through.

## 3. Anthropic via gateway

- Connector auth: **API key, bring your own**. You create the key in the Anthropic Console and the gateway keeps it off the Sprite. Usage bills to your Anthropic account [E]. It is not OAuth.
- Forwarded routes: **only** the Messages API (including `count_tokens` and Message Batches) and `/v1/models`. Files, skills and admin paths are rejected [E].
- URL: `POST https://api.sprites.dev/v1/gateway/anthropic/<conn_id>/v1/messages` [C][F2][AA]. Copy the exact base from `gateway_base_url` in `/v1/gateway/list`.
- Headers: send `content-type: application/json` and `anthropic-version: 2023-06-01` [AA example]. Do **not** send `x-api-key`. The gateway attaches the stored credential [C]. Unverified: whether the gateway also adds `anthropic-version`. It is cheap to send it yourself.
- Body: `model`, `max_tokens`, `messages` are required. `system` is optional [AA].
- Models [AM]: `claude-haiku-5-5` and `claude-sonnet-5-5` are valid Claude API IDs (dateless pinned snapshots). Both have 1M context and 128K max output, with adaptive thinking. Default effort is `medium` for Haiku and `high` for Sonnet. Haiku costs from $0.10/$0.50 per MTok and Sonnet $2/$10 per MTok.
- Streaming: `"stream": true` uses SSE [AA]. Nothing documents gateway support for SSE on the Anthropic connector (other connectors explicitly list SSE support) [E]. The forum report shows streams reaching the Sprite but stalling during the incident [F1], so streaming passes through. It does **not** get you past the timeout. Recommendation: non-streaming, small `max_tokens`. Check health cheaply with `GET .../v1/models`.
- Sensible preflight: `GET <base>/v1/models` (about 0.4 s per [F1]).

## 4. OpenRouter fallback

- Connector: your own OpenRouter key, or "managed access" with prepaid credits where your org has it enabled [E].
- Model slugs: `anthropic/claude-sonnet-5.5` and `anthropic/claude-haiku-5.5` (dots, not dashes) [OR].
- URL: **unverified**. It is probably `https://api.sprites.dev/v1/gateway/openrouter/<conn_id>/api/v1/chat/completions` (OpenAI-compatible shape), but the docs don't say whether `gateway_base_url` already includes `/api/v1`. Read `usage_snippet` from `/v1/gateway/list` before coding it.
- Note: the body shape differs from Anthropic (`choices[0].message.content`, not `content[0].text`), so a fallback needs a small adapter.

## 5. Sprite runtime

- OS: new Sprites run **Ubuntu 26.04** [M]. An older doc says 25.10 [W]. Python is preinstalled [W]. **No Python version is documented.** Run `python3 --version` on the Sprite. Ubuntu 26.04's default python3 should be 3.13 or later (unverified). The stdlib `http.server`, `urllib.request` and `json` cover the planned server.
- Service (exact syntax) [S]:
  ```
  sprite-env services create sensei --cmd python3 --args "server.py" --dir /home/sprite/sensei --env "PORT=8080" --http-port 8080
  ```
  `--cmd` takes only the binary. `--args` is comma-separated. Other flags: `--needs`, `--duration` (default 5s), `--no-stream` [S]. The proxy routes to **8080 by default**. `--http-port` also makes the service **start automatically on an incoming request** while the Sprite is asleep. Only one service may hold an HTTP port (a second gets 409) [S]. Services restart when the Sprite wakes [W].
- Public URL: `sprite url update --auth public`. Set it back with `--auth sprite` (org-only, the default). Run `sprite url` to show the URL and auth mode [CLI]. Equivalent: `sprite config update --url-auth public` [W]. "Public URLs are accessible to anyone on the internet" [CLI], so the app needs its own guard if it does anything with side effects.
- Sleep [L][K]: the Sprite pauses about 30 s after activity stops (no running command, open TCP connection or active service traffic). A warm pause freezes memory and wakes in 100–500 ms. A cold pause drops processes and memory and wakes in 1–2 s. Disk persists (files, SQLite). Open TCP connections do not survive a pause.
- **Background distill job** [K]: a background thread inside the HTTP service is **not** protected once the triggering request returns. Hold the Sprite awake with the Tasks API on `/.sprite/api.sock`:
  ```
  sprite-env curl -X POST /v1/tasks -d '{"name":"distill","expire":"5m"}'
  sprite-env curl -X PUT  /v1/tasks/distill -d '{"expire":"5m"}'   # heartbeat every ~60s
  sprite-env curl -X DELETE /v1/tasks/distill                       # when done
  ```
  The max `expire` is 1 h. Refresh it for longer jobs. **There is no `sprite-env tasks create` command in the docs.** The documented way is `sprite-env curl` against `/v1/tasks`. From Python, either run `subprocess` with `sprite-env curl ...` or speak HTTP over the unix socket (`http.client` with an `AF_UNIX` socket, Host `sprite`). Also write job progress to disk so a cold wake can resume it.

## Contradictions with the plan (stdlib Python server on a Sprite calling the GitHub and Anthropic connectors)

1. The plan holds overall. Nothing blocks a stdlib Python server. Python is preinstalled, 8080 is the default port, and both connectors exist.
2. `sprite-env tasks create` does not exist in the docs. Use `sprite-env curl -X POST /v1/tasks ...` with a heartbeat instead.
3. The Anthropic connector is your own API key, not OAuth. Someone must paste a Console key into the Sprites dashboard, and calls bill to that Anthropic account.
4. Both connectors deny every Sprite by default. Set an access policy (name prefix, label or allow-all) on **each** connector before the first call, or you get 403.
5. Plan for less than 60 s per LLM call, not 120 s, because of the reset reported in Nov 2026 [F1]. Streaming does not avoid the timeout.
6. Gateway calls only work from inside a running Sprite. Local development on a laptop needs a direct-API fallback (env var key, real api.anthropic.com and api.github.com URLs) or has to run on the Sprite.
7. The GitHub pulls list has no `since` filter. Use search (30/min) or filter by `merged_at` on the client.
