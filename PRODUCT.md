# Product

<!-- impeccable:product-schema 1 -->

## Platform
web

## Users
Cybersecurity students and security analysts who manage authorized web application assessments. The primary workspace is used to record target authorization, review scanner evidence, track remediation, and learn in isolated training applications.

## Product Purpose
Red Team Arena provides one workspace for authorized application security assessment, evidence-backed finding management, AI-assisted interpretation, remediation validation, training, and reporting. Success means users can trace assessment work back to a documented scope and can distinguish observed evidence from analysis or assumptions.

## Positioning
The platform joins explicitly scoped assessment records with findings, validation evidence, an isolated training environment, and human-reviewed AI analysis in one auditable workflow.

## Operating Context
Users work across targets and assessments within a workspace. They register authorized endpoints, import passive scanner reports or use the isolated VulnArena integration, review evidence, request Gemini analysis, record validation outcomes, compare assessments, and generate PDF report editions.

## Capabilities and Constraints
- The frontend is React and TypeScript. It communicates with a FastAPI backend through the same-origin `/api/v1` API.
- The implemented workspace includes authentication, target and scope management, assessments, finding import and triage, validation history, assessment comparison, PDF report editions, database-backed analytics, Gemini analysis, and VulnArena/ZAP training integration.
- Attack-path correlation and profile preference editing are not available in the current API. They must be identified as unavailable rather than represented with synthetic data.
- Scanner evidence and AI output are distinct. AI output requires human review and does not itself prove a finding or remediation.
- Testing is limited to registered authorization scope. VulnArena is an isolated training service; the frontend does not directly call its internal management API.

## Brand Commitments
Keep the Red Team Arena name and a professional, responsible application-security voice. Scope authorization and evidence provenance are core product commitments.

## Evidence on Hand
Real target, assessment, finding, validation, report, analytics, assistant, and training integration records are retrieved from the backend. No synthetic dashboard statistics or scanner events should be presented as product data. The user specified a CyberX Exposure Command Center screenshot as a visual reference, but no screenshot file was available in the project workspace; the supplied written direction is recorded in `DESIGN.md`.

## Product Principles
- Authorization is explicit and visible.
- Findings remain connected to their stored evidence and assessment.
- Absence from a later scan is not proof that an issue is fixed.
- AI assists review; people own security decisions.
- Training stays isolated from production targets and platform secrets.

## Accessibility & Inclusion
Maintain keyboard access, visible focus, readable contrast, responsive layouts, and reduced-motion support.
