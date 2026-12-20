# Phase 1 API

The base path is `/api/v1`. Requests and responses use JSON. Protected operations require `Authorization: Bearer <access_token>`. The OpenAPI contract at `/openapi.json` includes the request and response schemas. Each response carries an `X-Request-ID`.

`GET /healthz` is a non-versioned Compose readiness endpoint. It returns `{"status":"ok"}` only after a database `SELECT 1` succeeds and is excluded from the interactive API schema.

| Method | Path relative to base | Access | Success |
| --- | --- | --- | --- |
| POST | `/auth/register` | Public | 201. Creates a user and personal workspace, returns identity and membership. |
| POST | `/auth/login` | Public | 200. Returns bearer token and UTC expiry. |
| POST | `/auth/logout` | Signed in | 204. Revokes this login session. |
| GET | `/me` | Signed in | 200. Current identity and live workspace roles. |
| PUT | `/workspaces/{w}/members/{user}` | Owner | 204. Assigns an existing registered user the analyst or viewer role. |
| DELETE | `/workspaces/{w}/members/{user}` | Owner | 204. Revokes membership. The owner role is protected. |
| POST | `/workspaces/{w}/targets` | Owner | 201. Creates a target, attributes ownership and records authorization. |
| GET | `/workspaces/{w}/targets` | Member | 200. Lists active and suspended targets with offset, limit, total and items. |
| GET | `/workspaces/{w}/targets/{t}` | Member | 200. Returns target details and current grant entries. |
| PUT | `/workspaces/{w}/targets/{t}` | Owner | 200. Replaces the target definition and current authorization. |
| DELETE | `/workspaces/{w}/targets/{t}` | Owner | 204. Archives the target and revokes its current grants. |
| POST | `/workspaces/{w}/targets/{t}/assessments` | Owner or analyst | 201. Creates an assessment bound to the matching grant. |
| GET | `/workspaces/{w}/assessments` | Member | 200. Lists assessments, including those on archived targets. |
| GET | `/workspaces/{w}/assessments/{a}` | Member | 200. Returns the record with its original grant and closure details. |
| PUT | `/workspaces/{w}/assessments/{a}/closure` | Owner or analyst | 200. Closes the assessment and returns the record. Send an empty body. |

## Authenticate

Both public routes accept an email and password. Supported email addresses use an ASCII local part and a DNS domain. Passwords require at least 12 characters and fit within bcrypt's 72-byte UTF-8 input limit. The backend stores a salted bcrypt hash. Login issues a 30-minute HS256 JWT with a session ID, user ID, issuer, audience and expiration. Protected requests check the signature, claims, database session, user status and current membership. Logout revokes just the presented session. Configure TLS for bearer tokens sent beyond loopback. The single-worker service limits login and registration together to 20 attempts per minute per connecting peer. [FastAPI JWT authentication](https://fastapi.tiangolo.com/tutorial/security/oauth2-jwt/) · [PyJWT validation reference](https://pyjwt.readthedocs.io/en/stable/api.html)

Registration grants ownership only of the new personal workspace. An owner obtains a colleague's UUID from that colleague's profile and sends `{"role":"analyst"}` or `{"role":"viewer"}` to the membership route. Role changes take effect with the same bearer token on the next request.

## Register a target and open an assessment

Send the following body to the target collection. Substitute the engagement's real dates, origin and approval reference. The person recording the grant must have the target owner's testing authorization.

```json
{
  "name": "Course portal",
  "base_url": "https://portal.example.org",
  "description": "Student services application",
  "environment": "staging",
  "status": "active",
  "authorized_scope": {
    "authorization_ref": "Course approval 17",
    "valid_from": "2026-12-01T00:00:00Z",
    "valid_until": "2027-01-01T00:00:00Z",
    "endpoints": [{"method": "GET", "path": "/catalog"}]
  }
}
```

The owner and creation date come from the authenticated session and database. Environments are development, staging, production and training. Status may be active or suspended on writes. An origin is unique within a workspace, including after archival. An assessed target keeps its origin. Replacing its grant preserves the previous rows and their links to existing assessments.

Send the following body to the target's assessments collection. A successful response includes the assessment UUID, approver-granted scope UUID, creator, purpose and creation time.

```json
{
  "purpose": "Review the catalog response policy",
  "endpoint_url": "https://portal.example.org/catalog",
  "method": "GET"
}
```

The backend checks membership, target status, canonical scheme, host, effective port, method, literal path and the half-open time window from `valid_from` up to `valid_until`. Matching is case-sensitive for paths. DNS host case and default ports are normalized. Scope supports up to 64 exact endpoint entries. Paths use unreserved ASCII characters and slashes. Wildcards, query strings, fragments, percent encoding, dot segments, double slashes and user information are rejected. A trailing slash is significant. The check and the assessment insert hold the same target row lock used for archival and scope replacement. The stored scope ID identifies the precise historical authorization. Future assessment operations must repeat the live authorization check before accepting new work under an existing assessment.

## Review and close an assessment

The workspace assessment list and detail routes show the original origin, method, path, approval reference, approver and validity window. A retired grant includes its revocation time. These records remain readable after the target is archived.

An owner or analyst can close a record even after its grant expires. The first closure records the actor and time in the same transaction as the audit event. Retrying returns the original closure. An open record has null `closed_at` and `closed_by` fields. The grant and target must still be active for any future evidence submission.

## Pagination and errors

Request `?offset=0&limit=20` on the target and assessment collections. The minimum limit is 1 and maximum is 100. Rows are ordered by creation time and UUID. Archived targets disappear from the collection and individual target routes.

Errors have a `detail` field. Invalid fields produce a list with location, type and message. The API omits rejected input values from validation responses.

| Status | Meaning |
| --- | --- |
| 401 | Missing, invalid, expired or revoked credentials |
| 403 | Insufficient workspace role or operation outside active authorization |
| 404 | Unknown or inaccessible workspace, member or target |
| 409 | Duplicate identity/origin, protected owner, or attempted origin change after assessment |
| 422 | Malformed input, ambiguous endpoint or invalid authorization window |
| 429 | Authentication attempt limit reached |
| 503 | Database connection temporarily unavailable |

## Reporting and validation endpoints

- `GET /api/v1/workspaces/{workspace_id}/analytics` returns severity counts, OWASP category counts, remediation percentage, assessment history and common endpoints from stored rows.
- `POST /api/v1/workspaces/{workspace_id}/assessments/{assessment_id}/findings/{finding_id}/validations` records expected behavior, observed behavior, supporting evidence and verdict. A passing validation marks the finding fixed. A later failed validation reopens it.
- `GET /api/v1/workspaces/{workspace_id}/assessments/{assessment_id}/findings/{finding_id}/validations` returns the validation history for a finding, including reviewer, verdict, observations, evidence and date.
- `POST /api/v1/workspaces/{workspace_id}/assessments/compare` accepts `original_assessment_id` and `subsequent_assessment_id` for assessments of one target. Findings absent from the later import are listed as `not_observed`. They count as fixed only after a passing evidence-backed validation.
- `GET /api/v1/workspaces/{workspace_id}/assessments/{assessment_id}/report.pdf` publishes and downloads an immutable PDF edition.
- `GET /api/v1/workspaces/{workspace_id}/reports` lists persisted report editions and creation dates.
- `GET /api/v1/workspaces/{workspace_id}/reports/{report_id}/download` downloads the stored bytes for an existing edition without creating a new edition.

The initial PDF contains an executive summary, assessment scope, methodology, target and dates, severity statistics, detailed findings, scanner evidence, business impact language, remediation guidance and conclusion. The report avoids asserting impact that is not in the stored finding.

## Training integration and passive ZAP

Training registry routes are workspace-authenticated. Owners register and synchronize VulnArena; members can check health and retrieve a scenario's live detail. `POST /api/v1/workspaces/{workspace_id}/training/assessments/{assessment_id}/zap-scans` accepts one `endpoint_url` and returns a queued scan identifier. The worker rechecks current GET authorization, the exact origin/path and target status, and live VulnArena health. It makes one request through the internal ZAP API, waits for passive analysis, imports actual alerts, and associates records with that assessment. It does not crawl, spider, follow redirects, or run active scanning. Poll `GET /api/v1/workspaces/{workspace_id}/training/zap-scans/{scan_id}` for status. See [PHASE7_GUIDE.md](../PHASE7_GUIDE.md) for Docker network setup and the actual-service E2E procedure.
