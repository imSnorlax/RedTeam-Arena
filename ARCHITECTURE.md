# Architecture proposal

## Implemented Phase 1 decisions

The backend foundation uses the requested layered `app/api`, `core`, `database`, `models`, `schemas`, `repositories`, `services` and `utils` packages. The Phase 1 contract uses short-lived bearer JWTs backed by revocable PostgreSQL sessions, bcrypt password hashes and self-registration into a personal workspace. Owners invite registered users into existing workspaces. Exact method/path grants narrow the original whole-origin scope. The local Compose stack runs PostgreSQL, migrations and a loopback API. The gateway, browser client and later product modules remain planned. See the [current API](docs/API.md) and [startup guide](README.md).

## Deployment and trust boundaries

Use a modular monolith. One FastAPI service owns the business rules and database transactions. A Vite-built React/TypeScript client uses Tailwind CSS and a typed API client generated from FastAPI's OpenAPI schema. PostgreSQL is the system of record. This keeps an import, its observations and its audit event in one transaction, and gives a student one backend to run and debug.

```mermaid
flowchart LR
    User[Analyst browser] -->|HTTPS| Edge[Gateway and React assets]
    Edge -->|/api/v1| API[FastAPI]
    API -->|SQLAlchemy| DB[(PostgreSQL)]
    API -->|Opt-in redacted request| AI[Google Gemini]
    Lab[Local training app] -->|Ordinary response observed locally| ZAP[Analyst's ZAP]
    ZAP -->|Report file| User
```

The gateway terminates TLS and serves both the frontend and API under one origin. Only the gateway publishes a platform port. Give the gateway and API a frontend network, and the API and database a separate internal network. Restrict backend internet egress to the configured Gemini endpoint through deployment egress policy. Compose network membership alone does not implement hostname filtering. Use a named database volume, a separate migration identity and a restricted application identity. [Docker Compose networks](https://docs.docker.com/reference/compose-file/networks/)

## Proposed repository layout

Only the four design documents exist after this review step. The tree describes files to add by milestone. Each backend feature owns its routes, Pydantic schemas, SQLAlchemy models and service functions as needed.

```text
AI-Red-Team-Arena/
├── PROJECT_SPEC.md
├── ARCHITECTURE.md
├── DATABASE_DESIGN.md
├── DEVELOPMENT_ROADMAP.md
├── README.md
├── .gitignore
├── .env.example                   # variable names and non-secret defaults
├── compose.yaml                   # gateway, api, migration task, postgres
├── deploy/
│   ├── gateway/                   # TLS, static assets, API routing
│   └── runbooks/                  # setup, restore, retention, egress
├── backend/
│   ├── Dockerfile
│   ├── pyproject.toml
│   ├── alembic.ini
│   ├── migrations/versions/
│   ├── app/
│   │   ├── main.py                 # application factory and route registration
│   │   ├── core/                   # settings, errors, sessions, permission checks
│   │   ├── db/                     # engine, base and transaction dependencies
│   │   ├── modules/
│   │   │   ├── identity/
│   │   │   ├── workspaces/
│   │   │   ├── targets/
│   │   │   ├── assessments/
│   │   │   ├── imports/
│   │   │   ├── findings/
│   │   │   ├── analytics/
│   │   │   ├── assistant/
│   │   │   ├── training/
│   │   │   ├── validations/
│   │   │   ├── reports/
│   │   │   └── audit/
│   │   └── integrations/           # ZAP format adapter and Gemini client
│   └── tests/{unit,integration}/
├── frontend/
│   ├── Dockerfile
│   ├── package.json
│   ├── index.html
│   ├── vite.config.ts
│   ├── tsconfig.json
│   ├── src/
│   │   ├── app/                    # router, session, workspace selection
│   │   ├── api/                    # generated types and request wrapper
│   │   ├── components/             # forms, tables, evidence and status views
│   │   ├── features/               # screens grouped by the nine product modules
│   │   └── styles/                 # Tailwind entry point and theme
│   └── tests/
├── training/
│   ├── compose.yaml                # independent, local-only Compose project
│   ├── app/                        # custom app, benign content and header policy
│   ├── exercises/                  # review objectives and remediation criteria
│   └── tests/
├── scripts/                        # first owner, migrations and restore checks
└── tests/e2e/                      # browser-to-PostgreSQL workflows
```

## API and frontend contract

FastAPI routes validate input and resolve the authenticated user. A shared dependency resolves current workspace membership. Feature services check the requested operation, assessment scope and state, then use one SQLAlchemy session per operation. Pydantic response schemas expose an explicit field set. React owns navigation, forms and filters. It refetches affected records after mutations and shows loading, empty, failure, conflict and permission states. UI visibility is a convenience. Access control runs on every backend request. [OWASP authorization guidance](https://cheatsheetseries.owasp.org/cheatsheets/Authorization_Cheat_Sheet.html)

| Route family under `/api/v1` | Contract |
| --- | --- |
| `/sessions`, `/me`, `/workspaces` | Create/revoke an opaque cookie session, read the current identity and list memberships. |
| `/workspaces/{w}/members`, `/targets` under that workspace | Manage roles and target origins. Owner actions include granting or revoking assessment authorization. |
| `/workspaces/{w}/assessments/{a}/imports` | Accept one bounded JSON upload, return counts and a receipt, or return field-level validation errors. |
| Assessment children `/observations`, `/findings`, `/analytics` | List evidence, edit triage using a revision precondition and aggregate stored observations. |
| Finding children `/analyses`, `/validations` | Review allowed AI inputs, submit approved inputs and record a human validation. |
| Assessment children `/training-sessions`, `/reports` | Track an exercise locally performed by the analyst, publish a snapshot and retrieve it by ID. |

All assessment and finding routes include workspace and parent assessment context. Lists have bounded pagination and allowlisted sort/filter fields. Return 401 for a missing session, 404 for an inaccessible resource, 403 for a prohibited action on an accessible resource, 409 for a stale revision or state conflict, and 413 for an oversized import. Include a request ID and safe error detail. Keep evidence and credentials out of logs.

## Passive import, inventory and training

1. The analyst selects an authorized assessment and uploads a ZAP Traditional JSON report without request/response bodies. Start with a 5 MiB limit, 5,000 instances and bounded string lengths and nesting. Enforce limits while receiving and parsing, including decompressed size if the gateway accepts compressed requests. Pin the supported report shape and passive rule catalog with a compatibility fixture. ZAP publishes multiple report variants. [ZAP report add-on](https://www.zaproxy.org/docs/addons/reports/changelog/)
2. Validate the site and each instance origin against the frozen assessment origin, canonicalizing scheme, host and effective port. Reject credentials in URLs, malformed URLs, ambiguous authorities and mixed-origin reports as a unit. Skip unrecognized or non-passive rule IDs and return skipped counts. Reject unsupported formats or zero eligible instances with an explanation. An empty post-fix result can still support a separate manual validation.
3. Strip URL queries/fragments and discard message bodies and headers. Redact sensitive path segments before storage. Compute the upload digest during ingestion. Persist the receipt, normalized observations and finding links atomically. Derive the dashboard from these rows. Uploaded evidence is attributed to its submitter and is never proof that a host was contacted.
4. Run the custom training app in its own Compose project with a dedicated network and disposable data. Bind its UI only to loopback using a hostname distinct from the platform cookie host, with a separate browser profile for lab work. Give it no platform volume, secret, Docker socket or shared network. Deny lab egress and access to host services using host firewall policy. Verify these boundaries on the supported host at acceptance.
5. The analyst starts and resets the lab locally, registers an exercise in the platform and reviews the application's response policy. They import a real baseline report, apply the exercise's configuration correction and record fresh evidence. An import can be associated with the selected training session. The platform records learner-reported progress and reviewed evidence. There is no runtime callback, platform login in the lab or server-initiated connection to a target.

## Gemini data contract

An owner enables external processing for the workspace. The analyst opens one finding and previews the exact outbound data: catalog rule title, rule ID, reviewed severity and approved control category. Generate these from a server-side allowlist. Exclude hostnames, URLs, free text, raw evidence, credentials and identities. The request binds approval to the finding revision and a digest of the preview. Rebuild and compare the payload on submission and recheck membership, consent and rate budget before dispatch.

The backend adapter reads `GEMINI_API_KEY` exclusively from the backend process environment and explicitly supplies it to the Python `google-genai` client. Select a supported model via backend configuration. The frontend receives an availability flag. Request structured fields for explanation, potential impact, remediation, validation criteria and uncertainty. Apply Pydantic schema and length validation, render output as plain text and label it as an AI draft. The client exposes the text-generation operation only. Human reviewers own all finding state changes. [Google GenAI SDK](https://ai.google.dev/gemini-api/docs/libraries) · [Gemini structured output](https://ai.google.dev/gemini-api/docs/structured-output)

Use a bounded synchronous provider call for this small-team release. Commit a pending analysis with a unique request key before calling Google, release the database connection during I/O and record the outcome in a new transaction. Apply per-workspace quotas, a concurrency ceiling and a deadline. Repeated submissions with the same key return the existing result or pending state. Expire stale pending rows as outcome unknown. A fresh analyst request is required after an ambiguous timeout to avoid silent duplicate charges. Save provider/model, prompt version, sanitized inputs and finding revision. Display unavailable, failed and stale states explicitly.

## Platform risks and controls

| Risk | Proposed control and verification |
| --- | --- |
| Session theft or forged browser mutations | Argon2id password hashes, rotating opaque sessions, host-only Secure/HttpOnly/SameSite cookies, CSRF tokens and Origin validation for writes. Rate-limit login and test logout revocation. [OWASP CSRF guidance](https://cheatsheetseries.owasp.org/cheatsheets/Cross-Site_Request_Forgery_Prevention_Cheat_Sheet.html) |
| Cross-workspace evidence disclosure | Scope every query and download by membership and parent IDs. Enforce composite foreign keys and test with two independent workspaces. |
| Malicious reports, stored scripts or resource exhaustion | Accept the documented bounded JSON shape, escape all displayed evidence, disable external resources in report views and test malformed input. [OWASP file upload guidance](https://cheatsheetseries.owasp.org/cheatsheets/File_Upload_Cheat_Sheet.html) |
| Server-side request forgery | Treat target URLs and imported links as data. Restrict provider routing to deployment configuration. Verify that imports and exports generate zero outbound target requests. |
| AI disclosure, fabricated advice or prompt injection | Use catalog-derived inputs, preview, workspace opt-in, strict output validation, human review and cost limits. Record provider failures without prompt or secret logging. |
| Lab compromise affecting the platform | Enforce the network, host, browser and credential separation above. Run lab containers unprivileged, drop capabilities, limit CPU/memory and reset disposable storage between exercises. Shared-kernel containment is a residual risk. Use a dedicated VM for shared instruction. |
| Evidence loss, tampering or retention beyond purpose | Limit database grants, version findings, append audit events transactionally and freeze report payloads. Encrypt backup storage, restrict operator access, set retention with the workspace owner and test restoring a backup. Host/database administrators remain trusted. |
