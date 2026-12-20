# Cold-start runbook — full project recovery after a reboot

Everything below assumes the machine was powered off and nothing is running.
Nothing in this procedure deletes data, resets databases or drops volumes.

## 0. Prerequisites (check once)

- Docker Engine 28+ with Compose v2: `docker version && docker compose version`
- Python 3.12 and `python3 -m venv` support
- Node.js with npm for frontend tooling
- curl
- Repository present at `~/RedTeam-Arena` with git history intact:
  `cd ~/RedTeam-Arena && git log --oneline` (expect `7b246a7` on `main`)

If the repository folder is missing, restore it from your remote (once pushed)
or from your backup copy before continuing.

## 1. Confirm secrets and local state

The root `.env` file is deliberately untracked. It must exist with these keys:
`POSTGRES_PASSWORD`, `ARENA_DB_PASSWORD`, `JWT_SECRET`, `VULNARENA_RESET_TOKEN`,
`VULNARENA_API_TOKEN`, `ZAP_API_KEY`, `GEMINI_API_KEY`, `GEMINI_MODEL`.

```bash
cd ~/RedTeam-Arena
ls -l .env && cut -d= -f1 .env
```

- If `.env` exists: keep it exactly as it is. Passwords are tied to the existing
  `arena_data` volume and to the VulnArena integration token digest.
- If `.env` is missing entirely (fresh machine, no volumes):
  generate fresh secrets and store the lab tokens as described in section 4.

Never print secret values into notes, slides or chat output.

## 2. Rebuild the local Python tooling (only if `.venv` is gone)

```bash
cd ~/RedTeam-Arena
python3 -m venv .venv
.venv/bin/pip install -r backend/requirements-test.txt
.venv/bin/pip install -r training/vulnarena/requirements-test.txt
```

`.venv` is git-ignored; recreating it changes nothing else.

## 3. Start the isolated VulnArena lab first

The lab creates the shared external `vulnarena_front` network that Arena joins.

```bash
cd ~/RedTeam-Arena/training/vulnarena
docker compose up -d --build --wait
```

Verify from the Docker host only:

```bash
curl --noproxy '*' --resolve vulnarena.localhost:8765:127.0.0.1 \
  --fail --silent http://vulnarena.localhost:8765/ >/dev/null && echo lab-ok
```

Optional deeper check from the lab directory:

```bash
python3 tools/verify_isolation.py
```

## 4. Confirm or mint the integration token

- If `.env` already contains a non-empty `VULNARENA_API_TOKEN`, skip this step:
  the lab stores only a digest of that token and keeps validating it.
- Only when you are establishing a fresh lab with no stored integration token:

```bash
docker compose -f training/vulnarena/compose.yaml exec shop \
  python -m shop.cli integration-token
```

Copy the one-time printed bearer value into root `.env` as
`VULNARENA_API_TOKEN` before starting Arena. Also make sure
`VULNARENA_RESET_TOKEN` in `.env` matches the token the lab was started with
(it is read at lab startup). These commands are for the repo root:

```bash
cd ~/RedTeam-Arena
docker compose -f training/vulnarena/compose.yaml exec shop \
  python -m shop.cli integration-token
```

## 5. Start the Arena stack (database, migrations, backend, frontend)

From the repository root:

```bash
cd ~/RedTeam-Arena
docker compose up -d db
```

Migration gate — required the first time revision `0009` is applied to an
existing database. Take and verify a backup, then migrate:

```bash
umask 077
backup="$HOME/arena-before-phase7-$(date -u +%Y%m%dT%H%M%SZ).dump"
docker compose exec -T db sh -c 'PGPASSWORD="$POSTGRES_PASSWORD" pg_dump -U "$POSTGRES_USER" -d "$POSTGRES_DB" -Fc' > "$backup"
test -s "$backup" && chmod 600 "$backup"
docker compose exec -T db pg_restore --list - < "$backup" >/dev/null && echo backup-ok
docker compose run --rm migrate alembic upgrade head
docker compose run --rm migrate alembic current
```

On a brand-new machine with no `arena_data` volume the migration runs
automatically; running the explicit commands above is still harmless.

Then bring up the application services and the private ZAP service:

```bash
docker compose up -d --build backend frontend
docker compose --profile training up -d zap
```

Health checks (real HTTP probes, not container-status assumptions):

```bash
curl --fail --silent http://127.0.0.1:8000/healthz && echo backend-ok
curl --fail --silent http://127.0.0.1:5173/ >/dev/null && echo frontend-ok
docker compose ps   # every service should report healthy, not just running
```

Browse the app at http://127.0.0.1:5173 and the API docs at
http://127.0.0.1:8000/docs.

## 6. Run the test suites

```bash
cd ~/RedTeam-Arena
.venv/bin/python -m pytest -q backend/tests                 # backend, SQLite mode
(cd backend && ../.venv/bin/python -m pytest -q)           # equivalent form
(cd training/vulnarena && ../../.venv/bin/python -m pytest -q tests)  # lab suite
npm --prefix frontend test                                  # frontend Vitest
npm --prefix frontend run build                              # production build
python3 training/evaluation/test_evaluation.py              # dataset + metric checks
```

Optional PostgreSQL migration/privilege coverage (uses only its own throwaway
test schema, drops nothing else):

```bash
docker compose --profile test run --build --rm tests
```

## 7. Re-run or re-inspect the AI evaluation

The committed evidence files live in `training/evaluation/results/`. To rerun:

```bash
cd ~/RedTeam-Arena
python3 training/evaluation/build_dataset.py --check
set -a; . ./.env; set +a
.venv/bin/python training/evaluation/run_evaluation.py --split test --with-gemini
.venv/bin/python training/evaluation/metrics.py \
  --predictions training/evaluation/results/<latest predictions-*.jsonl> \
  --config     training/evaluation/results/<matching config-*.json>
```

The runner exits 2 with `BLOCKED` when Gemini is unavailable; that is the
honest outcome to report, never a substitute prediction. Recomputation writes
new timestamped summary/config files and leaves prior artifacts untouched.

## 8. Live demonstration rehearsal (unseen input)

1. Register a workspace owner at http://127.0.0.1:5173 and keep the session.
2. In **Training arena**, register the VulnArena target with an explicit GET
   grant covering the endpoint you will demonstrate (for example
   `/training/specimens/headers`), then check and sync the integration.
3. Open an assessment on that granted path.
4. Run the live runner with your demo account:

```bash
cd ~/RedTeam-Arena
export ARENA_E2E_EMAIL='owner@example.test'
read -rsp 'Arena password: ' ARENA_E2E_PASSWORD; export ARENA_E2E_PASSWORD; echo
export ARENA_E2E_WORKSPACE_ID='workspace-uuid'
export ARENA_E2E_ENDPOINT_PATH='/training/specimens/headers'
.venv/bin/python scripts/phase7-live-e2e.py
```

Every `PASS` follows a real HTTP response and a persisted record. A service or
provider failure prints `BLOCKED` with exit status 2; report that outcome as is.

## 9. Shutdown

```bash
cd ~/RedTeam-Arena
docker compose --profile training stop zap
docker compose stop backend frontend
docker compose -f training/vulnarena/compose.yaml stop
```

`docker compose down` without `-v` also works and keeps the `arena_data`
volume. Never use volume-removing flags or database resets.

## 10. Quick troubleshooting

- Backend fails to start: check `docker compose logs migrate backend`; the
  migrate service must complete before the API starts.
- ZAP scan queued but failing: verify `docker compose ps zap` reports healthy
  and that `ZAP_API_KEY` in `.env` matches the compose environment.
- Training integration shows `error`: run the training check endpoint or
  re-sync; confirm the lab gateway answers the loopback curl in section 3.
- Frontend tests fail on a fresh clone: run `npm --prefix frontend install`
  before `npm --prefix frontend test`.
- Gemini evaluation blocked: confirm `GEMINI_API_KEY` presence and that the
  venv has `google-genai` installed; the blocked run is still a valid result.
