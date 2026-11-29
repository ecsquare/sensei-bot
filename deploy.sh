#!/bin/sh
# Deploy the committed code to the Sprite: migrate, copy it, send the Claude token, restart the service.
# Secrets live on the Sprite in ~/.sensei.env (mode 600), which the app loads at startup. They never go
# into git, a command line, or the service definition.
set -e
S=${SPRITE:-sensei}
D=/home/sprite/sensei
# Migrate Supabase first: new code must never run against an old schema.
[ -f .env ] || { echo "Missing .env with DATABASE_URL; can't migrate before deploying." >&2; exit 1; }
(set -a; . ./.env; set +a; .venv/bin/alembic upgrade head && .venv/bin/alembic check) || { echo "Migration failed; not deploying." >&2; exit 1; }

git ls-files sensei requirements.txt | tar -cf - -T - | sprite exec -s "$S" --stdin --no-port-forward -- sh -c "mkdir -p $D && tar -xf - -C $D"

# Only ANTHROPIC_TOKEN leaves this machine, over stdin; other lines in the Sprite's file (SUPABASE_CONN) are kept.
if grep -q '^ANTHROPIC_TOKEN=' .env; then
  grep '^ANTHROPIC_TOKEN=' .env | sprite exec -s "$S" --stdin --no-port-forward -- sh -c '
    umask 077; f=$HOME/.sensei.env; touch "$f"
    { grep -v "^ANTHROPIC_TOKEN=" "$f" || true; cat; } > "$f.tmp" && mv "$f.tmp" "$f" && chmod 600 "$f"'
else
  echo "No ANTHROPIC_TOKEN in .env: digests stay off." >&2
fi

sprite exec -s "$S" --no-stdin --no-port-forward -- sh -c "
  set -e; cd $D
  [ -d .venv ] || python3 -m venv .venv
  .venv/bin/pip install -q -r requirements.txt
  sprite-env services delete sensei >/dev/null 2>&1 || true
  sprite-env services create sensei --cmd $D/.venv/bin/uvicorn --args sensei.app:app,--host,0.0.0.0,--port,8080 \
    --dir $D --http-port 8080 >/dev/null
  sleep 4; curl -sf -o /dev/null localhost:8080/ && echo 'Sensei is up'
"
