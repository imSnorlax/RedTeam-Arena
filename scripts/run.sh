#!/usr/bin/env bash
# One-command startup for AI Red Team Arena.
#
# Usage:
#   scripts/run.sh              start lab + database + backend + frontend + ZAP
#   scripts/run.sh --tests       also run backend/lab/frontend/evaluation test suites
#   scripts/run.sh --eval        also rerun the AI evaluation (needs GEMINI_API_KEY in .env)
#   scripts/run.sh --status      only print service health
#   scripts/run.sh --stop        stop services gracefully (no volumes touched)
#
# The script never deletes data, resets databases, drops volumes or edits .env.

set -euo pipefail

repo_root="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$repo_root"

lab_compose="training/vulnarena/compose.yaml"

need() { command -v "$1" >/dev/null 2>&1 || { echo "Missing required command: $1" >&2; exit 2; }; }
need docker; docker compose version >/dev/null; need curl; need python3

say()  { printf '\n==> %s\n' "$*"; }
fail() { echo "BLOCKED: $*" >&2; exit 2; }

health_url() { # url label
  local url="$1" label="$2" i
  for i in $(seq 1 30); do
    if curl --fail --silent --max-time 3 "$url" >/dev/null 2>&1; then echo "$label ok"; return 0; fi
    sleep 2
  done
  fail "$label did not become healthy ($url)"
}

env_value_set() { grep -Eq "^$1=..*$" .env; }

case "${1:-start}" in
  --stop)
    say "Stopping services (volumes and data are preserved)"
    docker compose --profile training stop zap 2>/dev/null || true
    docker compose stop backend frontend 2>/dev/null || true
    docker compose -f "$lab_compose" stop 2>/dev/null || true
    exit 0
    ;;
  --status)
    say "Service status"
    docker compose ps
    docker compose -f "$lab_compose" ps
    exit 0
    ;;
esac

say "Checking local secrets (.env is never printed or modified)"
[[ -f .env ]] || fail "root .env is missing; see docs/RUNBOOK.md section 1"
for key in POSTGRES_PASSWORD ARENA_DB_PASSWORD JWT_SECRET ZAP_API_KEY VULNARENA_RESET_TOKEN VULNARENA_API_TOKEN; do
  env_value_set "$key" || fail ".env must define a non-empty $key"
done
if ! env_value_set GEMINI_API_KEY; then
  echo "Note: GEMINI_API_KEY is absent; Gemini features and evaluation will report blocked."
fi

say "Starting the isolated VulnArena lab (creates the shared training network)"
docker compose -f "$lab_compose" up -d --build --wait
for i in $(seq 1 15); do
  if curl --noproxy '*' --resolve vulnarena.localhost:8765:127.0.0.1 \
       --fail --silent --max-time 3 http://vulnarena.localhost:8765/ >/dev/null 2>&1; then
    echo "lab storefront ok"; break
  fi
  [[ $i -eq 15 ]] && fail "VulnArena storefront did not answer on loopback"
  sleep 2
done

say "Starting the Arena database"
docker compose up -d --wait db

say "Applying migrations only when the database is behind head (backup gate first)"
current="$(docker compose run --rm migrate alembic current 2>/dev/null | tail -n 1 || true)"
if printf '%s' "$current" | grep -q '(head)'; then
  echo "Schema already at head; no migration needed."
else
  umask 077
  backup="$HOME/arena-start-$(date -u +%Y%m%dT%H%M%SZ).dump"
  docker compose exec -T db sh -c 'PGPASSWORD="$POSTGRES_PASSWORD" pg_dump -U "$POSTGRES_USER" -d "$POSTGRES_DB" -Fc' > "$backup"
  [[ -s "$backup" ]] || fail "database backup is empty; aborting migration"
  docker compose exec -T db pg_restore --list - < "$backup" >/dev/null
  echo "verified backup: $backup"
  docker compose run --rm migrate alembic upgrade head
fi
docker compose run --rm migrate alembic current

say "Building and starting backend and frontend"
docker compose up -d --build --wait backend frontend

say "Starting the private passive ZAP service"
docker compose --profile training up -d --wait zap

say "Health checks (real HTTP probes)"
health_url http://127.0.0.1:8000/healthz backend
health_url http://127.0.0.1:5173/ frontend
docker compose ps

echo
echo "Workspace UI : http://127.0.0.1:5173"
echo "API docs     : http://127.0.0.1:8000/docs"
echo "Lab storefront: http://vulnarena.localhost:8765 (loopback only)"

if [[ "${1:-}" == "--tests" || "${2:-}" == "--tests" ]]; then
  say "Running test suites"
  [[ -x .venv/bin/python ]] || { python3 -m venv .venv; .venv/bin/pip install -r backend/requirements-test.txt -r training/vulnarena/requirements-test.txt; }
  (cd backend && ../.venv/bin/python -m pytest -q)
  (cd training/vulnarena && ../../.venv/bin/python -m pytest -q tests)
  npm --prefix frontend test
  python3 training/evaluation/test_evaluation.py
fi

if [[ "${1:-}" == "--eval" || "${2:-}" == "--eval" ]]; then
  say "Rerunning the AI evaluation"
  set -a; . ./.env; set +a
  .venv/bin/python training/evaluation/run_evaluation.py --split test --with-gemini || status=$?
  [[ "${status:-0}" == "2" ]] && echo "BLOCKED: Gemini evaluation unavailable; recorded as blocked, nothing faked."
  latest="$(ls -t training/evaluation/results/predictions-test-*.jsonl | head -1)"
  config="${latest/predictions-/config-}"
  python3 training/evaluation/metrics.py --predictions "$latest" --config "$config"
fi

echo
echo "Startup complete. To stop later: scripts/run.sh --stop"
