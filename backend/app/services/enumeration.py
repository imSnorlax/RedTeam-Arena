"""
Gemini-driven analysis of exactly one authorized training endpoint.

The stream never crawls beyond the assessment's granted method/path, never
follows redirects, and only runs for the registered VulnArena training target.
Page evidence is redacted with the same rules as the finding assistant, and
model output must be a fenced JSON array before anything is persisted.
"""
from __future__ import annotations

import asyncio
import hashlib
import json
import re
from datetime import UTC, datetime
from typing import AsyncIterator
from urllib.parse import urlsplit, urlunsplit

import httpx
from google import genai
from google.genai import types
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import gemini_settings, vulnarena_settings
from app.models import Assessment, AssessmentScope, AuditEvent, Evidence, Target, Vulnerability
from app.services.ai import _redact as redact

REQUEST_TIMEOUT = 10  # seconds for the single authorized request
SYSTEM_ANALYSIS = """You are a cautious application-security analyst.
You receive HTTP evidence fetched from exactly one authorized training endpoint.
Rules:
- Base every finding strictly on the provided evidence. Do not invent issues.
- Never claim code execution or exploitability without evidence.
- State when evidence is missing instead of guessing.
- End your response with a ```json ... ``` block containing a findings array.
- Each finding: title, severity (critical/high/medium/low/info), cvss_score (0.0-10.0),
  cwe (CWE-NNN), owasp_category, affected_endpoint, description, remediation, evidence_excerpt.
- Never emit credentials, tokens, or personal data verbatim.
"""
ANALYSIS_PROMPT = """Authorized passive review — single endpoint evidence below.
## Target origin
{origin}
## Authorized endpoint ({method} {path})
## Response evidence
{page_detail}
---
Report only conditions observable in this evidence. If nothing is observable, return an empty findings array.
Output the findings array as a final ```json``` block:
```json
[
  {{"title": "...", "severity": "...", "cvss_score": 0.0, "cwe": "CWE-NNN",
    "owasp_category": "...", "affected_endpoint": "...", "description": "...",
    "remediation": "...", "evidence_excerpt": "exact excerpt from the evidence"}}
]
```
"""
SEVERITY_MAP = {
    "critical": "critical", "high": "high", "medium": "medium",
    "low": "low", "info": "info", "informational": "info",
}


def _rewrite_fetch_url(url: str) -> tuple[str, str]:
    """Inside the backend container the lab hostname resolves locally; use the gateway."""
    parsed = urlsplit(url)
    host_header = parsed.netloc
    if "vulnarena.localhost" in parsed.netloc:
        fetch_url = urlunsplit(parsed._replace(netloc="gateway:8080"))
    else:
        fetch_url = url
    return fetch_url, host_header


async def _fetch_page(client: httpx.AsyncClient, url: str) -> dict | None:
    """Fetch the one authorized URL and return structured, redacted evidence."""
    fetch_url, host_header = _rewrite_fetch_url(url)
    headers = {
        "User-Agent": "RedTeamArena-Enumerator/1.0 (authorized security assessment)",
        "Accept": "text/html,application/json,*/*;q=0.8",
        "Host": host_header,
    }
    try:
        r = await client.get(fetch_url, headers=headers, timeout=REQUEST_TIMEOUT)
    except Exception:
        return None
    safe_headers = {}
    for k, v in r.headers.items():
        if k.lower() in ("authorization", "cookie", "set-cookie", "proxy-authorization"):
            safe_headers[k] = "[REDACTED]"
        else:
            safe_headers[k] = redact(str(v))[:300]
    cookies = []
    for raw_cookie in r.headers.get_list("set-cookie") if hasattr(r.headers, "get_list") else [r.headers.get("set-cookie", "")]:
        if not raw_cookie:
            continue
        lower = raw_cookie.lower()
        cookies.append({
            "name": raw_cookie.split("=")[0].strip(),
            "httponly": "httponly" in lower,
            "secure": "secure" in lower,
            "samesite": "samesite" in lower,
        })
    forms = [{"tag": redact(tag)[:300]} for tag in
             re.findall(r"<form[^>]*>", r.text[:30000], re.IGNORECASE)][:8]
    return {
        "url": url,
        "status": r.status_code,
        "headers": safe_headers,
        "body": redact(r.text[:8000]),
        "forms": forms,
        "cookies": cookies,
    }


def _parse_findings(text: str, origin: str) -> list[dict]:
    """Parse only the fenced ```json findings array; anything else is invalid output."""
    match = re.search(r"```json\s*([\s\S]+?)\s*```", text, re.IGNORECASE)
    if not match:
        return []
    try:
        data = json.loads(match.group(1))
    except (json.JSONDecodeError, ValueError):
        return []
    if isinstance(data, dict):
        data = data.get("findings", data.get("vulnerabilities", []))
    if not isinstance(data, list):
        return []
    out = []
    for item in data:
        if not isinstance(item, dict):
            continue
        severity = SEVERITY_MAP.get(str(item.get("severity", "")).lower().strip(), "info")
        title = str(item.get("title", "Untitled finding"))[:200]
        ep_path = urlsplit(str(item.get("affected_endpoint", origin))).path or "/"
        fingerprint = hashlib.sha256(
            "\0".join((title.casefold(), urlsplit(origin).netloc, ep_path,
                       str(item.get("cwe") or ""))).encode()).hexdigest()
        out.append({
            "title": title,
            "description": str(item.get("description", ""))[:5000],
            "remediation_recommendation": str(item.get("remediation", ""))[:4000],
            "severity": severity,
            "cvss_score": _cvss(item.get("cvss_score")),
            "owasp_category": str(item.get("owasp_category") or "")[:100] or None,
            "cwe": _cwe(item.get("cwe")),
            "affected_endpoint": str(item.get("affected_endpoint", origin))[:820],
            "evidence_excerpt": str(item.get("evidence_excerpt", ""))[:2500],
            "fingerprint": fingerprint,
        })
    return out


def _cvss(value):
    try:
        v = float(value)
        return v if 0 <= v <= 10 else None
    except (TypeError, ValueError):
        return None


def _cwe(value):
    match = re.search(r"\d+", str(value or ""))
    return f"CWE-{match.group()}" if match else None


def _authorized(db: Session, workspace_id, assessment_id):
    row = db.execute(select(Assessment, AssessmentScope, Target).join(
        AssessmentScope, Assessment.scope_id == AssessmentScope.id).join(
        Target, AssessmentScope.target_id == Target.id).where(
        Assessment.id == assessment_id, Target.workspace_id == workspace_id)).first()
    if not row:
        return None
    assessment, scope, target = row
    now = datetime.now(UTC)
    if (assessment.closed_at or scope.revoked_at
            or scope.valid_from.replace(tzinfo=UTC) > now
            or scope.valid_until.replace(tzinfo=UTC) <= now):
        return "closed", None
    if (target.status != "active" or target.environment != "training"
            or target.base_url != vulnarena_settings()["target_origin"]
            or scope.method != "GET" or scope.origin != target.base_url
            or not scope.path):
        return "scope", None
    return None, (assessment, scope, target)


async def stream_enumeration(db: Session, member, assessment_id, workspace_id) -> AsyncIterator[str]:
    def sse(payload: dict) -> str:
        return f"data: {json.dumps(payload)}\n\n"

    def audit(action, entity_id):
        db.add(AuditEvent(workspace_id=workspace_id, actor_id=member.user_id,
                          entity_id=entity_id, action=action))

    blocked, ctx = _authorized(db, workspace_id, assessment_id)
    if blocked == "closed":
        yield sse({"type": "error", "text": "Assessment is closed, revoked, or expired."})
        return
    if ctx is None:
        yield sse({"type": "error", "text": "Assessment not found."})
        return
    if blocked == "scope":
        yield sse({"type": "error", "text": "Enumeration is restricted to an open GET grant on the registered VulnArena training target."})
        return
    assessment, scope, target = ctx
    key, model = gemini_settings()
    if not key:
        yield sse({"type": "error", "text": "GEMINI_API_KEY is not configured."})
        return
    audit("enumeration.requested", assessment.id)
    db.commit()
    target_url = scope.origin + scope.path
    yield sse({"type": "log", "text": f"[*] Authorized endpoint: {scope.method} {scope.path} on {scope.origin}"})
    yield sse({"type": "log", "text": f"[*] Model: {model}"})
    yield sse({"type": "log", "text": "[*] Fetching the authorized endpoint once (no redirects)..."})
    fetch_error = ""
    try:
        async with httpx.AsyncClient(follow_redirects=False) as client:
            page = await _fetch_page(client, target_url)
    except Exception as exc:
        page = None
        fetch_error = str(exc)[:200]
    if page is None:
        audit("enumeration.failed", assessment.id)
        db.commit()
        yield sse({"type": "error", "text": f"[!] The authorized request failed. {fetch_error}".strip()})
        return
    yield sse({"type": "log", "text": f"[+] Fetched {page['status']} with {len(page['forms'])} form(s), {len(page['cookies'])} cookie(s)"})
    page_detail = (
        f"### {page['url']}\nStatus: {page['status']}\n"
        f"Headers:\n{json.dumps(page['headers'], indent=2)[:2000]}\n"
        + (f"Cookies (attributes): {json.dumps(page['cookies'])}\n" if page["cookies"] else "")
        + (f"Forms:\n{json.dumps(page['forms'], indent=2)[:1500]}\n" if page["forms"] else "")
        + f"Body (excerpt):\n{page['body'][:3000]}"
    )
    prompt = ANALYSIS_PROMPT.format(origin=scope.origin, method=scope.method,
                                    path=scope.path, page_detail=page_detail[:28000])
    yield sse({"type": "log", "text": "[*] Sending redacted endpoint evidence to Gemini..."})
    full_text = ""
    client = None
    try:
        client = genai.Client(api_key=key, http_options=types.HttpOptions(timeout=180_000))
        stream = client.aio.models.generate_content_stream(
            model=model,
            contents=prompt,
            config=types.GenerateContentConfig(
                system_instruction=SYSTEM_ANALYSIS,
                temperature=0.2,
                max_output_tokens=12000,
            ),
        )
        async for chunk in await stream:
            text = getattr(chunk, "text", None)
            if text:
                full_text += text
                for line in text.splitlines():
                    line = line.strip()
                    if line:
                        yield sse({"type": "gemini", "text": line})
                await asyncio.sleep(0)
    except Exception as exc:
        code = getattr(exc, "code", None)
        message = "Gemini rate limit. Try again shortly." if code == 429 else \
            f"Gemini error: {type(exc).__name__}: {str(exc)[:200]}"
        audit("enumeration.failed", assessment.id)
        db.commit()
        yield sse({"type": "error", "text": f"[!] {message}"})
        return
    finally:
        if client is not None and hasattr(client, "aclose"):
            await client.aclose()
    findings = _parse_findings(full_text, scope.origin)
    if "```json" not in full_text.lower():
        audit("enumeration.failed", assessment.id)
        db.commit()
        yield sse({"type": "error", "text": "[!] Gemini did not return the required structured JSON block; nothing was saved."})
        return
    yield sse({"type": "log", "text": f"[*] Findings parsed: {len(findings)}"})
    created = skipped = 0
    for row in findings:
        existing = db.scalar(select(Vulnerability).where(
            Vulnerability.assessment_id == assessment_id,
            Vulnerability.fingerprint == row["fingerprint"]))
        if existing:
            skipped += 1
            continue
        vuln = Vulnerability(
            assessment_id=assessment_id,
            title=row["title"],
            description=row["description"],
            remediation_recommendation=row["remediation_recommendation"],
            severity=row["severity"],
            cvss_score=row["cvss_score"],
            owasp_category=row["owasp_category"],
            cwe=row["cwe"],
            affected_endpoint=row["affected_endpoint"],
            verification_status="new",
            remediation_status="open",
            fingerprint=row["fingerprint"],
            scanner_ref="gemini-enumeration",
        )
        db.add(vuln)
        db.flush()
        excerpt = (
            f"Source: Gemini endpoint analysis\n"
            f"Target: {scope.origin}\n"
            f"Finding: {row['title']}\n"
            f"Endpoint: {row['affected_endpoint']}\n"
            f"Evidence: {row['evidence_excerpt'] or 'No supporting excerpt was supplied; treat as unverified.'}"
        )[:4000]
        db.add(Evidence(vulnerability_id=vuln.id, submitted_by=member.user_id,
                        source="Gemini endpoint analysis", excerpt=redact(excerpt)))
        created += 1
    audit("enumeration.completed", assessment.id)
    db.commit()
    yield sse({"type": "log", "text": f"[+] New findings saved: {created}"})
    if skipped:
        yield sse({"type": "log", "text": f"[~] Duplicates skipped: {skipped}"})
    yield sse({"type": "done", "created": created, "skipped": skipped})
