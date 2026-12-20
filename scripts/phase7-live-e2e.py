#!/usr/bin/env python3
"""Real service-to-service Phase 7 check. Never substitutes fixtures for services."""
import os
import sys
import time
from datetime import UTC, datetime, timedelta

import httpx


def blocked(message: str):
    print(f"BLOCKED: {message}", file=sys.stderr, flush=True)
    raise SystemExit(2)


def main():
    base = os.getenv("ARENA_BASE_URL", "http://127.0.0.1:8000").rstrip("/")
    email, password, workspace = (os.getenv(name, "") for name in
                                  ("ARENA_E2E_EMAIL", "ARENA_E2E_PASSWORD", "ARENA_E2E_WORKSPACE_ID"))
    if not email or not password or not workspace:
        blocked("set ARENA_E2E_EMAIL, ARENA_E2E_PASSWORD and ARENA_E2E_WORKSPACE_ID for an owner account in a disposable training workspace")
    try:
        with httpx.Client(base_url=base, timeout=httpx.Timeout(12, connect=3), follow_redirects=False) as client:
            response = client.get("/healthz")
            response.raise_for_status()
            login = client.post("/api/v1/auth/login", json={"email": email, "password": password})
            login.raise_for_status()
            token = login.json()["access_token"]
            client.headers["Authorization"] = f"Bearer {token}"
            print("PASS: Arena readiness and authentication")

            integrations = client.get(f"/api/v1/workspaces/{workspace}/training")
            integrations.raise_for_status()
            current = next((row for row in integrations.json() if row.get("provider") == "vulnarena"), None)
            if current is None:
                now = datetime.now(UTC)
                path = os.getenv("ARENA_E2E_ENDPOINT_PATH", "/training/specimens/headers")
                body = {"target": {
                    "name": "VulnArena live integration check",
                    "base_url": os.getenv("VULNARENA_TARGET_ORIGIN", "http://vulnarena.localhost:8765"),
                    "description": "Non-destructive live Phase 7 integration verification",
                    "environment": "training", "status": "active",
                    "authorized_scope": {"authorization_ref": os.getenv("ARENA_E2E_AUTHORIZATION_REF", "Local VulnArena training authorization"),
                        "valid_from": now.isoformat(), "valid_until": (now+timedelta(hours=2)).isoformat(),
                        "endpoints": [{"method": "GET", "path": path}]}}}
                registered = client.post(f"/api/v1/workspaces/{workspace}/training/register", json=body)
                registered.raise_for_status()
                current = registered.json()
            check = client.post(f"/api/v1/workspaces/{workspace}/training/{current['target_id']}/check")
            check.raise_for_status()
            current = check.json()
            if current["status"] != "ready":
                probe = client.post(f"/api/v1/workspaces/{workspace}/training/{current['target_id']}/check")
                probe.raise_for_status()
            sync = client.post(f"/api/v1/workspaces/{workspace}/training/{current['target_id']}/sync")
            sync.raise_for_status()
            current = sync.json()
            if current["scenario_count"] < 1:
                blocked("the live VulnArena registry returned no training scenarios")
            scenario_id = "VA-CONF-01"
            if not any(row["id"] == scenario_id for row in current["scenarios"]):
                blocked("the actual registry does not contain the documented HTTP-header training specimen")
            scenario = client.get(f"/api/v1/workspaces/{workspace}/training/{current['target_id']}/scenarios/{scenario_id}")
            scenario.raise_for_status()
            if scenario.json().get("mode") != "baseline":
                blocked("VA-CONF-01 must be in baseline mode to exercise its documented header specimen")
            print(f"PASS: authenticated VulnArena registry returned {current['scenario_count']} scenarios")

            target = client.get(f"/api/v1/workspaces/{workspace}/targets/{current['target_id']}")
            target.raise_for_status()
            path = os.getenv("ARENA_E2E_ENDPOINT_PATH", "/training/specimens/headers")
            if not any(s["method"] == "GET" and s["path"] == path for s in target.json()["authorized_scope"]):
                blocked(f"the registered target does not currently authorize GET {path}; add a valid grant in Arena first")
            created = client.post(f"/api/v1/workspaces/{workspace}/targets/{current['target_id']}/assessments",
                                  json={"purpose": "Phase 7 live VulnArena passive scan verification", "method": "GET",
                                        "endpoint_url": target.json()["base_url"] + path})
            created.raise_for_status()
            assessment = created.json()
            print("PASS: authorized assessment created")

            started = client.post(f"/api/v1/workspaces/{workspace}/training/assessments/{assessment['id']}/zap-scans",
                                  json={"endpoint_url": target.json()["base_url"] + path})
            if started.status_code == 503:
                blocked(f"ZAP unavailable: {started.text[:300]}")
            started.raise_for_status()
            scan = started.json()
            deadline = time.monotonic() + 240
            while scan["status"] in {"queued", "running"} and time.monotonic() < deadline:
                time.sleep(2)
                state = client.get(f"/api/v1/workspaces/{workspace}/training/zap-scans/{scan['id']}")
                state.raise_for_status()
                scan = state.json()
            if scan["status"] != "complete":
                blocked(f"actual ZAP passive scan did not complete: status={scan['status']} error={scan.get('error_message')}")
            print(f"PASS: ZAP {scan['zap_version']} passive scan completed; {scan['findings_imported']} findings created or updated")

            findings = client.get(f"/api/v1/workspaces/{workspace}/assessments/{assessment['id']}/findings")
            findings.raise_for_status()
            if not findings.json():
                blocked("ZAP executed but returned no finding to exercise Gemini analysis")
            first = findings.json()[0]
            analyzed = client.post(f"/api/v1/workspaces/{workspace}/assessments/{assessment['id']}/findings/{first['id']}/assistant/analyze",
                                   json={"message": "Analyze only the stored ZAP evidence, compare documented training scenarios, and identify missing evidence."})
            if analyzed.status_code == 503:
                blocked(f"Gemini is not configured: {analyzed.text[:300]}")
            analyzed.raise_for_status()
            history = client.get(f"/api/v1/workspaces/{workspace}/assessments/{assessment['id']}/findings/{first['id']}/assistant")
            history.raise_for_status()
            if not history.json().get("items"):
                blocked("Gemini returned a response but analysis history was not persisted")
            print("PASS: Gemini analysis stored for a live scanner finding")

            report = client.get(f"/api/v1/workspaces/{workspace}/assessments/{assessment['id']}/report.pdf")
            report.raise_for_status()
            if report.headers.get("content-type", "").split(";")[0] != "application/pdf" or not report.content.startswith(b"%PDF-"):
                blocked("report response was not a valid PDF")
            editions = client.get(f"/api/v1/workspaces/{workspace}/reports")
            editions.raise_for_status()
            if not any(row["assessment_id"] == assessment["id"] and row["pdf_available"] for row in editions.json()):
                blocked("PDF bytes were returned but no persistent report edition was recorded")
            print("PASS: database-backed PDF report generated and downloaded")
    except httpx.ConnectError as exc:
        blocked(f"required service is unreachable: {exc.request.url}")
    except httpx.TimeoutException as exc:
        blocked(f"service timed out: {exc.request.url}")
    except httpx.HTTPStatusError as exc:
        blocked(f"live API step returned HTTP {exc.response.status_code}: {exc.request.url} ({exc.response.text[:300]})")


if __name__ == "__main__":
    main()
