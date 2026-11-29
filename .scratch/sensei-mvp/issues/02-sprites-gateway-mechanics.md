# Sprites gateway mechanics for GitHub and Anthropic

Type: research
Status: resolved
Blocked by:
Parent: ../map.md

## Question

What are the exact request shapes and limits for calling **GitHub** (REST: list merged PRs, PR commits, PR files/diff) and **Anthropic** (Messages API: required headers such as `anthropic-version`, model ids `claude-haiku-5-5` / `claude-sonnet-5-5`) **through the Sprites API gateway**? Include: connection-ID discovery (`/v1/gateway/list`), the 120 s upstream timeout, rate limits, whether streaming works, and what the Sprite base image offers (python3 version, `sprite-env services create`, port 8080, public vs org URL auth). Is the Anthropic connector OAuth or bring-your-own-key, and is OpenRouter a fallback?

## Answer

Full notes: branch `research/sprites-gateway`, file `research/sprites-gateway.md` (throwaway, never merged). The plan holds with four corrections:

- **GitHub:** `https://api.sprites.dev/v1/gateway/github/<conn>/...` with no Authorization header (OAuth connector). Merged PRs come from `/search/issues?q=repo:O/R+is:pr+is:merged+merged:>=DATE` (30 requests/min, 1000 results). Then `/repos/O/R/pulls/{n}/commits` and `/pulls/{n}/files` (`patch` can be missing). The budget is 5k requests/hour.
- **Anthropic:** `POST .../gateway/anthropic/<conn>/v1/messages` with `anthropic-version: 2023-06-01` and no x-api-key. The connector is **bring-your-own key, not OAuth**. Models: `claude-haiku-5-5`, `claude-sonnet-5-5`. OpenRouter fallback: `anthropic/claude-sonnet-5.5`, OpenAI-shaped (read `usage_snippet` first).
- **Limits:** design for **< 60 s per LLM call** (one report of resets at about 60 s). Every connector denies by default, so each needs an **access policy** matching the Sprite. Calls only work from inside the Sprite (401 elsewhere), so local prototyping uses a direct Anthropic key.
- **Runtime:** python3 is preinstalled on Ubuntu 26.04 (check the version). Service: `sprite-env services create sensei --cmd python3 --args server.py --dir /home/sprite/sensei --http-port 8080`. The Sprite sleeps about 30 s after the last activity. A background distill job must hold a **task**: `sprite-env curl -X POST /v1/tasks -d '{"name":"distill","expire":"5m"}'`, heartbeat with `PUT /v1/tasks/distill` about every 60 s, finish with `DELETE`. Persist progress to SQLite. `sprite-env tasks create` does not exist. A public URL (`sprite url update --auth public`) means side-effecting endpoints need a guard.
