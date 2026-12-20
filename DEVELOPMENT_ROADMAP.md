# Incremental development roadmap

**Current milestone** — Backend foundations include identity, scope, passive ZAP import, stored findings, AI analysis routes, reporting, validation and analytics. Container and provider integration checks remain environment-dependent.

| Milestone | Deliverable | Completion check |
| --- | --- | --- |
| 1. Foundation and identity | Compose gateway, React shell, FastAPI, PostgreSQL, Alembic, owner bootstrap, sessions and workspace roles. | Start from an empty database, sign in through the browser, reload the workspace after a restart and sign out. Reject cross-workspace reads, forged writes and revoked sessions. |
| 2. Scope and assessments | Target registration, canonical origins, authorization records, assessment lists and lifecycle. | An owner opens a dated assessment. An analyst can work within its scope. Expiration, revocation and closure block evidence writes. Verify the recorded approval survives target archival. |
| 3. First evidence workflow | ZAP JSON adapter, passive rule catalog, import receipt, observation inventory and triage. | Import a real sanitized report, follow a dashboard count to its source and edit a finding. Import it twice concurrently and check the counts and triage revision. Reject malformed, oversized and mixed-origin input atomically. |
| 4. Remediation and training | Validation history, review-based status changes, separate training Compose project and versioned header-policy exercise. | Use local responses to document a baseline and a corrected control. Record a passing review, then exercise a failed and an inconclusive review. Verify lab reset, separate browser credentials and blocked network paths to the platform, host services and internet. |
| 5. Gemini assistance | Owner opt-in, exact outbound preview, backend SDK adapter, revision binding, response validation and quotas. | With a backend-provided key and an opted-in test workspace, request a real analysis. Inspect the outbound field set and ensure the key is absent from browser assets and logs. Exercise a timeout, changed revision and disabled AI while manual triage remains usable. |
| 6. Reports and analytics | Dated report editions, authenticated print view, severity and review summaries. | Publish, edit a finding, then reopen the earlier report. Verify identical evidence and severity in that edition, updated live counts and access denial after membership removal. |
| 7. Release rehearsal | Pinned dependencies and images, migration runbook, retention procedure, restore exercise, TLS and deployment egress policy. | Restore into a clean environment, reconcile counts and report digests, run the end-to-end workflow and review the platform risks in ARCHITECTURE.md against the deployment. |

## Test and review strategy

Use unit tests for canonicalization, scope checks, grouping and redaction. Run integration tests against PostgreSQL for composite keys, concurrent imports, conflicting reviews and migrations. Browser tests exercise the same API as the shipped React app. Use sanitized report fixtures to test parser edge cases. A live local report import and a real provider call with approved non-sensitive fields establish the integration acceptance checks.

Review each milestone using its completion check before extending the next layer. Start with one supported report shape, one local exercise and one printable report format. Add new variants by extending the parser, exercise catalog or report schema with a version and compatibility checks. This preserves the provenance of records produced by earlier releases.

## Decisions presented for approval

1. A modular FastAPI backend, a same-origin React client and PostgreSQL on one Compose host.
2. One exact origin per assessment, role-based workspace access and an offline passive evidence workflow.
3. A separately operated local training app with analyst-mediated evidence transfer.
4. Workspace opt-in for Gemini, analyst approval of the exact data sent and human ownership of validation and triage.
5. A print-friendly immutable report edition as the first professional export.
