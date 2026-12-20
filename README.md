# AI Red Team Arena backend

Phase 1 provides registration, revocable JWT sessions, workspace roles, authorized targets and assessment records in PostgreSQL. An assessment records the endpoint and purpose an analyst is authorized to review. Workspace members can revisit the original grant after archival. Owners and analysts can close assessments with a dated audit event. The backend performs no network requests to targets.

## Start locally

Install Docker Engine with Compose v2. From the repository root, generate three independent secrets once. This command creates a private `.env` file and fails if the file already exists. An existing installation should keep its current secrets.

```bash
python3 - <<'PY'
import os, secrets
os.umask(0o077)
with open(".env", "x") as env:
    for name in ("POSTGRES_PASSWORD", "ARENA_DB_PASSWORD", "JWT_SECRET"):
        env.write(f"{name}={secrets.token_hex(32)}\n")
PY
docker compose up --build -d
docker compose ps -a
```

Open [Swagger UI](http://127.0.0.1:8000/docs) or [ReDoc](http://127.0.0.1:8000/redoc). Download the client contract from [OpenAPI JSON](http://127.0.0.1:8000/openapi.json). Register, log in, paste the returned token into Swagger's **Authorize** dialog and copy the workspace UUID from `GET /api/v1/me`. The [API guide](docs/API.md) includes a complete target and assessment example.

PostgreSQL initializes a named volume. Its initialization script creates the restricted `arena_api` login. The separate `migrate` service runs Alembic as `arena_migrate`. Successful migration allows the API service to start. Only the API binds a host port, on loopback. PostgreSQL initialization consumes its password settings on first volume creation. Rotating a database password on an existing installation also requires changing that database role's password. Rotating `JWT_SECRET` invalidates outstanding tokens. For shared access, terminate HTTPS at the deployment gateway.

```bash
docker compose logs migrate backend
docker compose run --rm migrate alembic current
docker compose down
```

The volume persists across ordinary stops. For backend development outside Compose, install `backend/requirements-test.txt` in a Python 3.12 virtual environment. From `backend/`, set `DATABASE_URL` to a `postgresql+psycopg://` URL for your migration identity, run `alembic upgrade head`, switch to the runtime identity and set `JWT_SECRET` before running `uvicorn app.main:app`. Standalone deployments provision their runtime role and table privileges as shown in the bootstrap script and migration. Compose handles usernames and passwords as separate fields, which supports reserved URL characters in passwords.

## Verify

```bash
docker compose --profile test run --build --rm tests
```

The PostgreSQL test profile creates a uniquely named schema, upgrades it, checks for ORM/migration drift, downgrades to base, upgrades again and exercises the API with the runtime role. Its teardown drops only that generated schema. The ordinary application schema and data are outside the test search path.

A faster local suite is available from `backend/` with `python -m pytest -q` after installing the test requirements. By default it creates a temporary file-backed SQLite database with foreign-key enforcement. It exercises HTTP, authentication and transaction behavior. Use the Compose profile for PostgreSQL migration, privilege and SQL-dialect coverage.

## Code and schema

| Location | Contents |
| --- | --- |
| `backend/app/api/` | HTTP routes, bearer authentication and workspace permission dependencies |
| `backend/app/core/` | Runtime configuration, JWT validation, password hashing and authentication throttling |
| `backend/app/models/`, `backend/app/database/` | Relational models, engine configuration and session lifecycle |
| `backend/app/schemas/`, `backend/app/utils/` | Request/response types, origin parsing and exact endpoint validation |
| `backend/app/services/`, `backend/app/repositories/` | Transactions, audit writes, scoped queries and pagination |
| `backend/migrations/`, `backend/alembic.ini` | Versioned schema, role seeds and runtime grants |
| `backend/tests/` | API, validation, database integrity and deployment-role tests |
| `backend/Dockerfile`, `backend/requirements*.txt`, `compose.yaml`, `deploy/postgres/` | Runtime, tests, migration task and database bootstrap |

See the [implemented database schema](DATABASE_DESIGN.md#phase-1-physical-schema) and [API and scope rules](docs/API.md). Vulnerabilities, evidence, AI analyses, reports and remediation records have persistent models in this phase. Their user workflows belong to subsequent milestones.

## VulnArena training store

The independent [VulnArena lab](training/vulnarena/README.md) has its own Compose project, SQLite database and local storefront. Its [scenario guide](training/vulnarena/SCENARIOS.md) identifies live specimens and defensive reviews. Phase 7's live registry, passive ZAP scanning, and Gemini wiring are documented in [PHASE7_GUIDE.md](PHASE7_GUIDE.md). Lab isolation is asserted by its test suite (`test_isolation_configuration`) and can be rechecked against a running lab with `python3 tools/verify_isolation.py` from `training/vulnarena/`.

## Finding triage, imports and audit trail

Assessment findings support three HTTP workflows beside the read routes: `POST /api/v1/workspaces/{workspace_id}/assessments/{assessment_id}/findings/import-zap` uploads one sanitized ZAP Traditional report (JSON or XML, at most 2 MB), `PATCH .../findings/{finding_id}` records triage, and a passing validation is the only way a finding becomes `fixed`. Every consequential action writes an audit event: workspace, membership, target and scope changes, assessment create/close/delete, report imports, finding triage, Gemini analysis requests, validation verdicts, report publication, ZAP scan queueing and completion. Members read their own workspace's trail with `GET /api/v1/workspaces/{workspace_id}/audit`; cross-workspace reads return 404 because the query is workspace-scoped like every other route.

The Gemini enumeration stream analyzes exactly one authorized GET endpoint of the registered VulnArena training target: it fetches that URL once without following redirects, redacts evidence with the same rules as the finding assistant, and persists findings only from a strict fenced-JSON model response. Requests for any other origin, method or environment are refused.

## AI evaluation

The evaluation task, dataset construction, deterministic baseline, runner and metrics live in `training/evaluation/`; dataset source, schema, split method and limitations are documented in [training/DATASET.md](training/DATASET.md) and results in [docs/EVALUATION.md](docs/EVALUATION.md).

```bash
python3 training/evaluation/build_dataset.py        # rebuild + validate the dataset
python3 training/evaluation/test_evaluation.py      # dataset and baseline unit checks
python3 training/evaluation/run_evaluation.py       # baseline-only run (no API key needed)
python3 training/evaluation/run_evaluation.py --with-gemini   # add real Gemini predictions
python3 training/evaluation/metrics.py --predictions training/evaluation/results/<latest-predictions-file>.jsonl --config training/evaluation/results/<matching-config-file>.json
```

The runner evaluates only the fixed test split, records provider failures as failure rows (never as predictions), and exits with status 2 when a requested Gemini run is blocked because `GEMINI_API_KEY` or the SDK is unavailable. Metric reports separate execution failures (for example an HTTP 503) from classification scoring, expose coverage against the split's total example count, list any example without an available output, and treat gold-null taxonomy rows as unscored rather than inventing a mapping. Reports distinguish executed runs from the repository's mocked adapter tests.

## Web workspace

For Phase 7, start the isolated VulnArena Compose project before Arena because it creates the shared internal training network. Follow the service credential, backup, and startup order in [PHASE7_GUIDE.md](PHASE7_GUIDE.md). The React dashboard is at http://127.0.0.1:5173 and FastAPI docs are at http://127.0.0.1:8000/docs. Register to create your personal workspace, or sign in.

## Reporting, validation and analytics

Assessment reports are generated from stored scope, findings, scanner remediation guidance and evidence, then saved as downloadable PDF editions. Analytics aggregate stored assessments and findings. Before and after comparison uses the same target and fingerprinted findings. A finding missing from a later scan is reported as not observed. A finding can be marked fixed only by a passing validation with recorded expected behavior, observed behavior and non-empty evidence. Phase 7 adds live training integration endpoints and a real, scope-limited passive ZAP workflow; see `PHASE7_GUIDE.md` for safe deployment and verification.
