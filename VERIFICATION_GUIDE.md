# AI Red Team Arena Verification Guide

This guide describes checks to run on a host with Docker Compose, Python 3.12, Node 22, npm, and network access for dependency downloads. Commands only start services, apply forward Alembic migrations, build assets, and run tests. They do not remove volumes or reset VulnArena data.

## 1. Install dependencies for local checks

From the repository root:

```bash
python3 -m venv .venv
.venv/bin/python -m pip install --upgrade pip
.venv/bin/python -m pip install -r backend/requirements-test.txt
npm --prefix frontend install --no-audit --no-fund
```

The backend runtime manifest includes FastAPI, Uvicorn, SQLAlchemy, Psycopg 3 with its binary distribution, Alembic, Pydantic 2, PyJWT, bcrypt, HTTPX, `python-multipart`, ReportLab, and the official Google GenAI Python SDK. The test manifest includes the runtime manifest, pytest, and an HTTPX range compatible with the supported FastAPI/Starlette test client stack. The backend runtime Docker target installs `backend/requirements.txt`; the test target adds `backend/requirements-test.txt`.

## 2. Configure environment

Copy `.env.example` to `.env` and set distinct strong values for `POSTGRES_PASSWORD`, `ARENA_DB_PASSWORD`, and `JWT_SECRET`. `GEMINI_API_KEY` is backend-only and optional for the core workflow. Phase 7 service credentials and startup ordering are described in [PHASE7_GUIDE.md](PHASE7_GUIDE.md). Do not commit `.env` or share its values in logs.

## 3. Build and start AI Red Team Arena

On an existing database, stop before these commands and follow the verified backup and database-owner approval gate in [PHASE7_GUIDE.md](PHASE7_GUIDE.md). The `backend` Compose service depends on the migration service and therefore automatically applies pending migrations when started.

```bash
docker compose build backend frontend
docker compose up -d --build db migrate
docker compose wait migrate
docker compose up -d --build backend frontend
```

Start VulnArena first as described in [PHASE7_GUIDE.md](PHASE7_GUIDE.md) to create the shared internal training network. Compose keeps PostgreSQL on the internal `database` network with the named `arena_data` volume. Only the API and Vite development server publish host ports, bound to loopback. The backend waits for the one-shot migration service to complete; the frontend waits for backend readiness. The API readiness check executes `SELECT 1` through its configured database connection.

Check services without exposing configuration values:

```bash
docker compose ps
curl --fail --silent --show-error http://127.0.0.1:8000/healthz
curl --fail --silent --show-error http://127.0.0.1:5173/
```

Migration 0009 requires an approved and verified backup first; follow the safe procedure in [PHASE7_GUIDE.md](PHASE7_GUIDE.md). Do not apply pending migrations to an existing database without that approval.

To apply pending forward migrations after backup and approval:

```bash
docker compose run --rm migrate alembic upgrade head
```

Review the migration files before applying them to a production database. Do not use `docker compose down -v` or remove the `arena_data` volume.

## 4. Run backend tests

Local SQLite suite:

```bash
.venv/bin/python -m pytest -q backend/tests
```

PostgreSQL and migration suite in the isolated Compose test profile:

```bash
docker compose --profile test run --build --rm tests
```

The PostgreSQL test fixture creates a randomly named test schema, runs migrations and API tests in that schema, and drops only that generated schema during teardown. It does not run against or reset the application schema. Do not override its `DATABASE_URL` or schema setup to point it at a production system.

The Phase 6 API workflow test uses a scoped loopback training target and a ZAP report fixture; it exercises import, validation, comparison, analytics, PDF publication, edition persistence, and download. It does not run active scanning.

## 5. Frontend verification

Frontend unit tests use Vitest and React Testing Library:

```bash
npm --prefix frontend test
```

Playwright is not configured because a browser runtime has not been verified. The frontend build/type-check command is:

```bash
npm --prefix frontend run build
```

This validates TypeScript and produces a production bundle; it is not an end-to-end browser test.

## 6. Start and check VulnArena

VulnArena intentionally has an independent Compose project and network. The shop container has `network_mode: none`; only its restricted gateway has a loopback-published port. Do not attach the shop or gateway to the Arena `database` network or mount Arena credentials/data into the lab.

```bash
docker compose -f training/vulnarena/compose.yaml up -d --build --wait
curl --noproxy '*' --resolve vulnarena.localhost:8765:127.0.0.1 \
  --fail --silent --show-error http://vulnarena.localhost:8765/
docker compose -f training/vulnarena/compose.yaml ps
```

The gateway health check validates the host-routed storefront. The shop health check validates the private Unix-socket service. VulnArena's SQLite data is held in its separate `lab_data` named volume. Ordinary `up`/restart commands preserve that volume. Do not run VulnArena's `reset` command as part of this guide.

## 7. End-to-end verification command

After configuring `.env` and installing local frontend dependencies, run:

```bash
./scripts/verify-e2e.sh
```

The Phase 6 script builds and starts PostgreSQL, applies pending migrations, starts the API and frontend, starts the isolated VulnArena lab, checks health endpoints, runs PostgreSQL-backed backend workflow tests, and builds the frontend. It leaves services and named volumes in place. Its workflow test imports a fixture rather than asking ZAP to scan a target. Follow the backup and authorization procedure above before running it against an existing database.

For the actual Phase 7 service-to-service workflow, use the live runner in [PHASE7_GUIDE.md](PHASE7_GUIDE.md). It checks registry, assessment, ZAP, Gemini and PDF behavior without fixtures and reports unavailable services as `BLOCKED`.

## What these checks do not establish

- A successful frontend build does not prove browser behavior; no browser suite is configured.
- The existing API test workflow does not make an HTTP call from Arena to VulnArena's integration API. The lab remains network isolated by design.
- The fixture import test is not a live ZAP run and does not exercise active scanning.
- No command in this guide resets, deletes, or recreates the persistent Arena or VulnArena database volumes.
