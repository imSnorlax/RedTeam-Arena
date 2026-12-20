"""Deterministic rule-based baseline for security-review classification.

The baseline consumes the same input text given to the Gemini classifier and
applies documented keyword rules derived from the laboratory's documented
controls. It never claims a category without a matching rule: unmatched input
returns an explicit insufficient-evidence outcome.
"""
from __future__ import annotations

ALLOWED_FAMILIES = ("injection", "xss", "access-control", "authentication", "server-side",
                    "misconfiguration", "cryptography", "api-security")

# Ordered rules: first match wins. Patterns are matched case-insensitively.
FAMILY_RULES = [
    ("api-security", ("api broken", "excessive data exposure", "missing rate limiting")),
    ("authentication", ("weak authentication", "password recovery", "session management")),
    ("injection", ("sql injection", "nosql injection", "command injection")),
    ("xss", ("xss", "cross-site scripting")),
    ("server-side", ("server-side request forgery", "path traversal", "local file inclusion",
                     "unsafe file handling")),
    ("misconfiguration", ("http headers", "debug configuration", "exposed sensitive files",
                          "insecure default configuration")),
    ("cryptography", ("password storage", "sensitive information", "cryptographic configuration")),
    ("access-control", ("object reference", "object-level authorization", "privilege escalation",
                        "authorization checks")),
]

# Coarse OWASP mapping only where the family implies one class. Families with
# heterogeneous registry mappings (server-side, api-security) abstain.
FAMILY_OWASP = {
    "injection": "A03:2021", "xss": "A03:2021", "access-control": "A01:2021",
    "authentication": "A07:2021", "misconfiguration": "A05:2021", "cryptography": "A02:2021",
}

FAMILY_REMEDIATION_HINT = {
    "injection": "Pass untrusted values as bound parameters and reject structured filter keys.",
    "xss": "Keep untrusted text in autoescaped or text-content sinks.",
    "access-control": "Enforce per-object authorization on every request.",
    "authentication": "Apply strength, recovery and session-lifetime controls.",
    "server-side": "Validate URLs, paths and uploads against an allow-list.",
    "misconfiguration": "Remove debug surfaces and apply explicit secure configuration.",
    "cryptography": "Use established password and secret storage with unpredictable identifiers.",
    "api-security": "Authorize object access, limit responses and rate-limit API endpoints.",
}


def predict(record: dict) -> dict:
    text = (record.get("input_text") or "").lower()
    matched_family = None
    matched_rule = None
    for family, patterns in FAMILY_RULES:
        for pattern in patterns:
            if pattern in text:
                matched_family, matched_rule = family, pattern
                break
        if matched_family:
            break
    if matched_family is None:
        return {
            "example_id": record["example_id"],
            "system": "baseline",
            "family": None,
            "owasp": None,
            "cwe": None,
            "severity": None,
            "evidence_refs": [],
            "remediation": None,
            "insufficient_evidence": True,
            "rationale": "No documented rule matched the input; the baseline does not claim a category.",
            "ok": True,
        }
    return {
        "example_id": record["example_id"],
        "system": "baseline",
        "family": matched_family,
        "owasp": FAMILY_OWASP.get(matched_family),
        "cwe": None,  # The baseline does not attempt CWE-level claims.
        "severity": None,  # No severity labels exist in the registry.
        "evidence_refs": [f"rule:{matched_rule}"],
        "remediation": FAMILY_REMEDIATION_HINT[matched_family],
        "insufficient_evidence": False,
        "rationale": f"Matched documented rule '{matched_rule}' for family '{matched_family}'.",
        "ok": True,
    }
