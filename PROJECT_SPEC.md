# AI Red Team Arena project specification

**Status** — Approved product baseline. Phase 1 implements backend identity, targets and assessment authorization. Its exact method/path scopes, registration and JWT contract are documented in the [API guide](docs/API.md).

## Starting point

Inspection of the project root found four empty directories, `.agents/`, `.aws/`, `.codex/` and `.git/`. Git did not recognize a repository. There was no application source, dependency manifest, database schema, migration history, Compose configuration, environment template, test suite or project instruction file. The stack below is the proposed foundation. The four design documents are the first deliverable.

## Intended outcome

An analyst can take a passive observation from an authorized web application through triage, remediation review and reporting. Every reported finding has a source, an assessment scope and a review history. A student can complete the same workflow using a disposable local training application. An empty workspace shows real empty states. Persistence, counts, exports and optional AI analysis all come from backend services.

## Roles and scope

A workspace groups a team's targets and assessments. A user can belong to several workspaces. An **owner** manages membership, enables external AI processing and records assessment authorization. An **analyst** works on authorized assessments, imports observations, reviews findings, requests analysis and produces reports. A **viewer** reads workspace assessments, sanitized evidence and published reports. Owners have analyst permissions. Registration creates a personal workspace and assigns its owner. Enrollment in an existing workspace is owner-managed. Membership removal revokes workspace access immediately.

A target is an application identified by an exact HTTP(S) origin. Each assessment fixes one origin, an owner-recorded authorization reference, an approver, a validity period and a purpose. An application at another origin requires separate authorization. Phase 1 grants exact HTTP method/path pairs within the origin. Each assessment references one grant. An authorization record documents a decision made by a person with authority over the target.

## Module requirements and acceptance

| Module | User outcome | Acceptance example |
| --- | --- | --- |
| Authentication and authorization | Sign in, select an authorized workspace and sign out. | A revoked member loses access on their next API request, including report downloads. |
| Target management | Register, archive and review an application's origin and assessment history. | Equivalent origin spellings resolve to one workspace target. Archiving preserves past reports. |
| Reconnaissance dashboard | Inspect methods, sanitized paths, observed rule IDs and counts derived from imported observations. | Each aggregate links to its source assessment. A target with no imports displays “No observations imported.” |
| Security assessment management | Open an authorized assessment, see its evidence and close it with a dated scope record. | Expired, revoked and closed assessments reject new evidence. Historical records remain readable. |
| Vulnerability management | Triage passive alerts into findings with severity, status, evidence and rationale. | Reimporting a report keeps existing triage. Multiple observations of a finding remain traceable. |
| Gemini assistant | Request an explanation of impact, mitigation and evidence limitations for one finding. | The analyst previews the outbound fields. A provider error leaves the finding and evidence intact. |
| Training arena | Review a custom local web application's security configuration, apply a hardening change and record the outcome. | Before and after observations from real local responses can be attached to the same training assessment. |
| Defense validation | Record a control reviewed, expected behavior, observed behavior and verdict. | A fix can be marked verified only with a passing review and supporting evidence. An inconclusive review keeps it open for follow-up. |
| Reporting and analytics | Publish a dated assessment report and view live triage and validation counts. | A published report retains the exact finding revisions, limitations and verdicts reviewed at publication. |

## First release decisions

- Analyst-supplied ZAP Traditional JSON is the interchange format. The importer accepts a versioned set of known passive rule IDs. The platform reads reports offline. Targets are identifiers, and adding an origin does not contact it.
- The training app teaches configuration review and remediation using a local control such as a missing response header. An assessment records whether its evidence concerns training or an authorized external application. Both use the same triage and validation workflow.
- A published report is a snapshot with scope, dates, methodology, executive summary, findings by severity, supporting observations, review outcomes and limitations. Provide an authenticated print-friendly HTML view for PDF export through the browser.
- Gemini is optional at workspace level. Manual triage, validation and reporting remain available when the key is absent or the provider is unavailable.
- The initial deployment serves a small team on one Compose host. The [architecture](ARCHITECTURE.md) specifies service boundaries and limits. The [data design](DATABASE_DESIGN.md) specifies integrity rules. The [roadmap](DEVELOPMENT_ROADMAP.md) defines the delivery sequence.
