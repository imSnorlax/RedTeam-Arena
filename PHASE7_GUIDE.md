# Phase 7 operator and verification guide

Phase 7 connects Arena to the separately deployed, intentionally vulnerable VulnArena service. Keep both services on a machine dedicated to local training. The Arena backend calls VulnArena's authenticated internal registry; the browser only calls Arena. OWASP ZAP has no host-published port and shares a Docker network only with the Arena backend and VulnArena gateway.

## Credentials and service ordering

Create unique, high-entropy values for `VULNARENA_RESET_TOKEN` and `ZAP_API_KEY`; keep them in the ignored root `.env` and never in frontend variables. Set the reset token before starting the VulnArena shop. `GEMINI_API_KEY` is consumed only by the Arena backend. VulnArena stores a digest of its integration bearer token; capture its one-time CLI output and put that value in Arena's `VULNARENA_API_TOKEN`.

Start VulnArena first so its isolated external network exists:

```sh
docker compose -f training/vulnarena/compose.yaml up -d --build
docker compose -f training/vulnarena/compose.yaml exec shop python -m shop.cli integration-token
```

Before the first command, add `VULNARENA_RESET_TOKEN` to root `.env`; VulnArena reads it at startup. Store the one-time integration bearer output as `VULNARENA_API_TOKEN` before starting Arena.

Before starting Arena, handle the database migration gate below. Starting the Arena backend runs `alembic upgrade head` through its Compose dependency. Do not start it against an existing database until the database owner has approved and reviewed a verified backup.

```sh
docker compose up -d db
umask 077
backup="$HOME/arena-before-phase7-$(date -u +%Y%m%dT%H%M%SZ).dump"
docker compose exec -T db sh -c 'PGPASSWORD="$POSTGRES_PASSWORD" pg_dump -U "$POSTGRES_USER" -d "$POSTGRES_DB" -Fc' > "$backup"
test -s "$backup"
chmod 600 "$backup"
docker compose exec -T db pg_restore --list - < "$backup" >/dev/null
# Proceed only after the database owner approves this verified backup.
docker compose run --rm migrate alembic upgrade head
docker compose run --rm migrate alembic current
```

Then start Arena and the private ZAP service:

```sh
docker compose up -d --build backend frontend
docker compose --profile training up -d zap
```

The VulnArena storefront is published only to host loopback at `http://127.0.0.1:8765` (use the configured `vulnarena.localhost` Host name). Its app container has `network_mode: none`, no host files or Docker socket, and only its gateway joins the internal `vulnarena_front` network. That network has no external routing. ZAP's API is reachable only inside the Docker network and is protected by `ZAP_API_KEY`.

## Registration and live workflow

Sign in to Arena as a workspace owner. Open **Training arena**, register VulnArena with explicit GET path grants, and inspect the application and scenario data returned from its live registry. Use check/sync to verify service status and timestamps. Create an assessment from a path that has a currently valid GET grant. Arena verifies that this is the configured training origin, that the assessment is open and in scope, and that VulnArena is healthy. The ZAP job then creates an isolated session, requests exactly that URL once without following redirects, waits for passive scanning to finish, imports the actual ZAP alert response, and stores source evidence. It does not spider or run active rules. Select a finding to request Gemini analysis; generated analysis remains advisory and is labeled for human review.

The reset endpoint is owner-only and requires a distinct reset token, current reset generation, and the exact confirmation phrase. It is intended only for deliberate classroom reset. It is never called as part of verification.

## Dependencies and local tests

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r backend/requirements-test.txt
npm --prefix frontend install
npm --prefix frontend test
npm --prefix frontend run build
```

Frontend tests use Vitest, React Testing Library, and jsdom. Playwright is not configured because this repo does not currently provide a verified browser runtime.

## Migration safety

Migration `0009` is a forward-only operational change for ordinary use: its downgrade drops training integration, scenario and ZAP scan records. Alembic's PostgreSQL version table is widened to 128 characters by the migration environment because existing revision `0008` exceeds Alembic's historical 32-character default. This affects only migration metadata. The commands above first preserve the existing database, then wait for owner approval before applying the revision. The assistant has not applied this migration. Do not use volume removal, database reset, or destructive downgrade commands.

## Live end-to-end verification

After migrating by the approved procedure and starting all services, provide an existing owner account in a disposable training workspace. The live runner makes additive records (a target if missing, an assessment, scan job, Gemini analysis, report) and never cleans or resets them. It will stop with `BLOCKED` if a service or valid result is unavailable; it uses no mocked services or report fixtures.

```sh
export ARENA_E2E_EMAIL='owner@example.test'
read -rsp 'Arena password: ' ARENA_E2E_PASSWORD; export ARENA_E2E_PASSWORD; echo
export ARENA_E2E_WORKSPACE_ID='workspace-uuid'
export ARENA_E2E_ENDPOINT_PATH='/training/specimens/headers'
.venv/bin/python scripts/phase7-live-e2e.py
```

The path must already be authorized on the registered training target. Configure `GEMINI_API_KEY` in backend environment and verify the ZAP and VulnArena integration health before expecting that sequence to pass. Each `PASS` is printed only after checking a real HTTP response and persisted record; an external-service error is reported as `BLOCKED` with exit status 2.

## API surface

All endpoints require an Arena session and workspace membership; writes use owner/analyst roles as noted in OpenAPI:

- `GET /api/v1/workspaces/{workspace_id}/training` — stored live integration statuses.
- `POST /.../training/register` — owner: retrieve application/scenarios and register its authorized target.
- `POST /.../training/{target_id}/check` — check actual connection health.
- `POST /.../training/{target_id}/sync` — owner: refresh scenario registry.
- `GET /.../training/{target_id}/scenarios/{scenario_id}` — retrieve live scenario details.
- `POST /.../training/{target_id}/reset` — owner: guarded training-only reset.
- `POST /.../training/assessments/{assessment_id}/zap-scans` — analyst: queue one in-scope passive scan.
- `GET /.../training/zap-scans/{scan_id}` — poll scan progress and outcome.
- Existing finding assistant endpoints store Gemini analysis history and return the structured, Pydantic-validated result.

OpenAPI at `/docs` is generated from the implemented Arena routes. The internal VulnArena registry itself is bearer-authenticated and should never be published through a public reverse proxy.
