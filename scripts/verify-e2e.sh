#!/usr/bin/env bash
set -euo pipefail

repo_root="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$repo_root"

if [[ ! -f .env ]]; then
  echo "Missing .env. Copy .env.example and set the required secrets first." >&2
  exit 2
fi

command -v docker >/dev/null || { echo "Docker CLI is required." >&2; exit 2; }
docker compose version >/dev/null
command -v curl >/dev/null || { echo "curl is required." >&2; exit 2; }
command -v npm >/dev/null || { echo "npm is required for the frontend build." >&2; exit 2; }

# Forward-only database migrations; the persistent arena_data volume is retained.
docker compose up -d --build db migrate
docker compose wait migrate
docker compose up -d --build backend frontend

# VulnArena stays in its own Compose project and isolated network.
docker compose -f training/vulnarena/compose.yaml up -d --build --wait

curl --fail --silent --show-error http://127.0.0.1:8000/healthz >/dev/null
curl --noproxy '*' --resolve vulnarena.localhost:8765:127.0.0.1 \
  --fail --silent --show-error http://vulnarena.localhost:8765/ >/dev/null

# The PostgreSQL fixture only creates and removes its own random test schema.
docker compose --profile test run --build --rm tests
npm --prefix frontend run build

echo "Verification commands completed. Services and persistent volumes were left running."
