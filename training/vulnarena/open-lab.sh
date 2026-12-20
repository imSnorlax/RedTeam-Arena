#!/bin/sh
set -eu
cd "$(dirname "$0")"

if ! docker info --format '{{.ServerVersion}}' >/dev/null; then
    echo "VulnArena could not start. This terminal cannot reach the Docker daemon (details above)." >&2
    exit 1
fi

if ! docker compose up --build -d --wait; then
    docker compose ps -a >&2
    docker compose logs --tail=30 shop gateway >&2
    exit 1
fi

url=http://vulnarena.localhost:8765/
if ! curl --fail --silent --show-error --noproxy '*' \
    --resolve vulnarena.localhost:8765:127.0.0.1 --retry 6 --retry-connrefused \
    --retry-delay 1 --max-time 5 "$url" | grep -Fq '<title>Paper Standard · VulnArena</title>'; then
    echo "The storefront did not pass its HTTP check." >&2
    docker compose logs --tail=30 shop gateway >&2
    exit 1
fi

echo "VulnArena is serving the storefront at $url"
if command -v xdg-open >/dev/null && [ -n "${DISPLAY:-}${WAYLAND_DISPLAY:-}" ]; then
    xdg-open "$url" >/dev/null 2>&1 &
fi
