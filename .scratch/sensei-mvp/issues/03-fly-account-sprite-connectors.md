# Fly account, Sprite and connectors provisioned

Type: task
Status: resolved
Blocked by:
Parent: ../map.md

## Question

The Sprite and connectors must exist before the build can be judged real. Human checklist:

1. Create or log in to a Fly.io account (Free plan covers hackathon compute).
2. Install the CLI: `curl https://sprites.dev/install.sh | bash`, then `sprite login`.
3. `sprite create sensei --label app:sensei --skip-console`
4. Dashboard → Sprites → Connectors: add **GitHub** (OAuth) and **Anthropic** (bring-your-own key: paste a key from console.anthropic.com; OpenRouter is the fallback). **Each connector denies all Sprites by default**: set its access policy to name prefix `sensei` or label `app:sensei`.
4b. On the Sprite: `python3 --version` (record it).
5. From inside the Sprite: `sprite exec -s sensei -- curl -s https://api.sprites.dev/v1/gateway/list`. Record the connection IDs and `gateway_base_url`s in the Answer.
6. `sprite url -s sensei` → record the URL.

Resolved when the gateway list shows both connectors as connected from inside the Sprite.

## Answer

Sprite `sensei` (org neil-barker), Python 3.13.17, URL https://sensei-blv2m.sprites.app (auth: sprite/org-only).
GitHub connector `pUlkrR2zQmFpm6JJ3OhyOg` (OAuth as ecsquare, scopes repo + read:org, policy name_prefix `sensei`), verified from inside the Sprite.
Anthropic connector deliberately deferred until the knowledge step.
Service: `sprite-env services create sensei --cmd python3 --args sensei.py --dir /home/sprite/sensei --http-port 8080`.
