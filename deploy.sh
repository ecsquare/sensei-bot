#!/bin/sh
# Deploy the committed code to the Sprite: copy it, install deps, restart the service.
# Settings live on the Sprite in ~/.sensei.env (SUPABASE_CONN), never in git.
set -e
S=${SPRITE:-sensei}
# Migrate Supabase first: new code must never run against an old schema.
[ -f .env ] || { echo "Missing .env with DATABASE_URL; can't migrate before deploying." >&2; exit 1; }
(set -a; . ./.env; set +a; .venv/bin/alembic upgrade head && .venv/bin/alembic check) || { echo "Migration failed; not deploying." >&2; exit 1; }
D=/home/sprite/sensei
git ls-files sensei requirements.txt | tar -cf - -T - | sprite exec -s "$S" --stdin --no-port-forward -- sh -c "mkdir -p $D && tar -xf - -C $D"
sprite exec -s "$S" --no-stdin --no-port-forward -- sh -c "
  set -e; cd $D
  [ -d .venv ] || python3 -m venv .venv
  .venv/bin/pip install -q -r requirements.txt
  ENV=\$(grep -v '^#' ~/.sensei.env | paste -sd, -)
  sprite-env services delete sensei >/dev/null 2>&1 || true
  sprite-env services create sensei --cmd $D/.venv/bin/uvicorn --args sensei.app:app,--host,0.0.0.0,--port,8080 \
    --dir $D --http-port 8080 --env \"\$ENV\" >/dev/null
  sleep 3; curl -sf -o /dev/null localhost:8080/ && echo 'Sensei is up'
"
