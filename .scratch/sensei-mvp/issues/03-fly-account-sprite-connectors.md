# Fly account, Sprite and connectors provisioned

Type: task
Status: open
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
