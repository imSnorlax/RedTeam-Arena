# PostgreSQL data design

**Status** — Logical schema for review. Alembic migrations will introduce these tables incrementally. The unit of authorization is a workspace. The unit of evidence collection and reporting is an assessment.

## Phase 1 physical schema

The initial Alembic revision implements the following 14 tables. The broader logical design below describes later milestones. Every implemented table has a UUID primary key and UTC-aware creation and update timestamps in PostgreSQL.

| Tables | Implemented relationship and integrity rule |
| --- | --- |
| `users`, `login_sessions` | Unique normalized email and salted password hash. Each expiring, revocable session references one user. The JWT session identifier selects this row. |
| `roles`, `workspaces`, `memberships` | The migration seeds owner, analyst and viewer. Each user/workspace pair has one membership and one role. |
| `targets` | Each target belongs to one workspace and references its owner. Workspace/origin is unique. A composite index supports ordered inventory pages. |
| `assessment_scopes` | Each row grants one target origin, method and path for a positive time window, with an authorization reference and approver. A partial unique index allows one current grant per target/method/path. Revocation preserves history. |
| `assessments` | The required scope foreign key ties a recorded purpose and creator to one historical grant. Target and workspace are derived through that grant. Nullable `closed_at` and `closed_by` record closure together. A database constraint requires both or neither. |
| `vulnerabilities`, `evidence` | Each severity-constrained vulnerability belongs to one assessment. Evidence references its vulnerability and submitter and records a source and excerpt. |
| `ai_analyses` | One vulnerability has many model outputs, each linked to a requester, model and prompt version. |
| `reports` | An assessment's positive edition numbers are unique. Each row records its publisher and a JSON snapshot. |
| `remediation_records` | Each review links a vulnerability and reviewer to expected and observed behavior and a constrained verdict. |
| `audit_events` | Workspace, actor, action, entity ID and timestamp are written in the same transaction as membership, target and assessment changes. The runtime role has insert/read privileges only on this table. |

The schema uses a single parent chain for assessment data. Storing the workspace only on the target prevents an assessment or evidence row from claiming a conflicting second workspace. The [initial revision](backend/migrations/versions/0001_foundation.py) creates the foundation. The [closure migration](backend/migrations/versions/0002_assessment_closure.py) adds the closure fields and grants the runtime role column-level update access.

## Entities and relationships

| Entity | Main fields | Relationships and constraints |
| --- | --- | --- |
| users | id, normalized_email, password_hash, active, created_at | Unique normalized email. Deactivate a user to preserve attribution. |
| sessions | id, user_id, token_digest, csrf_secret, expires_at, revoked_at | Many sessions per user. Unique digest of a random high-entropy token. Only the browser holds the session token. |
| workspaces | id, name, ai_enabled, created_at | Parent of memberships and targets. New workspaces start with AI disabled. |
| memberships | workspace_id, user_id, role, revoked_at | Primary key on the pair. Role is owner, analyst or viewer. Serialize changes to the last active owner by locking the workspace. |
| targets | id, workspace_id, name, canonical_origin, kind, archived_at | Unique origin per workspace. Kind is external or training. Origin and kind are immutable after the first assessment. |
| assessments | id, workspace_id, target_id, title, purpose, origin_snapshot, authorization_ref, authorized_by, valid_from, valid_until, state, revoked_at, closed_at | One target has many assessments. An owner opens an assessment after recording scope. Require valid_until after valid_from. Closing or revoking stops evidence and triage writes. |
| training_sessions | id, workspace_id, assessment_id, exercise_key, exercise_version, learner_id, started_at, finished_at, reflection | Many sessions per training assessment. Exercise key/version identifies a shipped curriculum entry. Progress records learner activity. |
| imports | id, workspace_id, assessment_id, training_session_id (optional), uploader_id, sha256, parser_version, catalog_version, accepted_count, skipped_count, received_at | A receipt represents one accepted file. Unique (assessment_id, sha256). A linked training session belongs to this assessment. |
| findings | id, workspace_id, assessment_id, rule_id, fingerprint_version, fingerprint, current_revision, created_at | Stable identity for triage. Unique (assessment_id, fingerprint_version, fingerprint). One finding may collect observations from several files. |
| observations | id, workspace_id, assessment_id, import_id, finding_id, instance_ordinal, method, redacted_path, rule_id, reported_risk, confidence | Many observations per import and finding. Unique (import_id, instance_ordinal). Observation order is local to a file. Source time is optional when supplied reliably. |
| finding_revisions | workspace_id, assessment_id, finding_id, revision, title, severity, status, rationale, editor_id, edited_at | Primary key (finding_id, revision). Full reviewed state per revision. The initial revision uses catalog defaults and the importer's user attribution. |
| analyses | id, workspace_id, assessment_id, finding_id, revision, requested_by, request_key, input_digest, approved_fields, provider, model, prompt_version, state, result, created_at, finished_at | Many analyses per finding revision. Unique (workspace_id, requested_by, request_key). Reject a reused key with a different input. Store bounded schema-validated JSON in approved_fields and result. |
| validations | id, workspace_id, assessment_id, finding_id, reviewed_revision, reviewer_id, control, expected, observed, evidence_excerpt, supporting_observation_id (optional), verdict, reviewed_at | Append one review per attempt. Verdict is pass, fail or inconclusive. Require a sanitized first-hand excerpt or a linked observation from the same finding. |
| reports | id, workspace_id, assessment_id, edition, published_by, published_at, schema_version, snapshot, content_digest | Unique (assessment_id, edition). Each immutable JSON snapshot contains the reviewed scope, summaries, finding revision IDs, evidence and validation IDs and their displayed values. |
| audit_events | id, workspace_id, actor_id, action, entity_type, entity_id, occurred_at, request_id, detail | Insert in the transaction that makes each workspace change. Detail is an allowlisted field set. Index by workspace and time. |

Use UUID entity IDs, timezone-aware PostgreSQL timestamps, explicit nullability and bounded text. Actor columns reference users. Every workspace child has a workspace foreign key. For a child pointing to a target or assessment, reference the parent's unique (workspace_id, id) pair. For links among observations, findings, imports, training sessions and revisions, include the assessment in composite foreign keys as well. For example, (workspace_id, assessment_id, import_id) references the unique (workspace_id, assessment_id, id) on imports. These constraints prevent an application mistake from attaching one customer's evidence to another customer's finding.

## Reading the model

```mermaid
erDiagram
    USERS ||--o{ SESSIONS : uses
    USERS ||--o{ MEMBERSHIPS : holds
    WORKSPACES ||--o{ MEMBERSHIPS : grants
    WORKSPACES ||--o{ TARGETS : owns
    TARGETS ||--o{ ASSESSMENTS : scopes
    ASSESSMENTS ||--o{ TRAINING_SESSIONS : records
    TRAINING_SESSIONS o|--o{ IMPORTS : labels
    ASSESSMENTS ||--o{ IMPORTS : receives
    ASSESSMENTS ||--o{ FINDINGS : tracks
    IMPORTS ||--|{ OBSERVATIONS : supplies
    FINDINGS ||--|{ OBSERVATIONS : groups
    FINDINGS ||--|{ FINDING_REVISIONS : versions
    FINDING_REVISIONS ||--o{ ANALYSES : informs
    FINDING_REVISIONS ||--o{ VALIDATIONS : examines
    ASSESSMENTS ||--o{ REPORTS : publishes
    WORKSPACES ||--o{ AUDIT_EVENTS : records
```

## Transactions and lifecycle

- **Import.** Parse and sanitize before opening the write transaction. Lock the assessment and recheck authorization, time window and state. Insert the receipt under its unique key. A duplicate returns the prior receipt and original session association. A new receipt upserts findings and inserts observations, initial revisions and the audit event in one commit. A parser or constraint failure rolls back the file. Store a digest for provenance and discard the uploaded bytes.
- **Finding identity.** For this release, group by passive rule ID, HTTP method and redacted path within an assessment. Hash an unambiguous versioned encoding of those values. Aggregating after redaction can group several resource instances. Preserve their separate observation IDs. An import never overwrites a review.
- **Triage.** Supported statuses are open, in remediation, verified, accepted risk and false positive. Require a rationale for disposition changes. Lock the finding, check the expected revision, append the next revision and update its pointer atomically. A passing validation of the current revision and the transition to verified share one transaction. A later failed review reopens a verified finding. Record inconclusive reviews without certifying remediation. A later import associated with a verified finding flags new evidence for review in the dashboard.
- **Reports and analytics.** Publish in one repeatable-read transaction. Serialize edition allocation per assessment and retry conflicting publication transactions. Render solely from the selected snapshot. Live severity counts use the current finding revisions. Observation counts use instance rows. A lack of later alerts cannot establish that a control passed.
- **Access and retention.** Index memberships by user, assessments by workspace/target, observations by assessment/import, findings by assessment and revisions by finding/time. Restrict cascading deletion on evidence relationships. Revoke sessions and archive closed work through normal product actions. An operator-managed purge follows the approved retention schedule, removes derived AI content and report snapshots alongside evidence, and accounts for backup expiry. Audit IDs may outlive the purged entities. Audit detail must exclude their sensitive contents.


## Phase 5 and 6 additions

The latest migrations extend findings with CVSS, CWE, endpoint, OWASP category, scanner remediation guidance, fingerprint and verification/remediation state. Assessment and fingerprint are unique together. Remediation records preserve reviewer verdict, expected and observed behavior, and validation evidence. Report rows store immutable JSON snapshots and the generated PDF bytes keyed by assessment edition. Assessment comparison reports absent findings as not observed unless a separate passing validation record supports a fixed classification. The final runtime grant migration also provisions the read/write privileges needed by `arena_api` for findings and evidence on databases initialized before those features were added.
