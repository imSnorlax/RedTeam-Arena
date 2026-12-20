"""Dataset and baseline validation tests.

These tests validate schema, split disjointness, label-leakage prevention and
baseline decision behavior. They contain no model calls and no mocked provider
results: they are deterministic unit checks.
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import baseline  # noqa: E402
import dataset  # noqa: E402


def test_dataset_builds_and_validates():
    records = dataset.assign_splits(dataset.build_records())
    problems = dataset.validate(records)
    assert problems == [], problems


def test_splits_are_disjoint_and_stratified():
    records = dataset.assign_splits(dataset.build_records())
    ids = {name: {r["example_id"] for r in records if r["split"] == name}
           for name in dataset.ALLOWED_SPLITS}
    assert not (ids["train"] & ids["test"]) and not (ids["dev"] & ids["test"])
    families_in_test = {r["category"] for r in records if r["split"] == "test"}
    assert len(families_in_test) >= 6


def test_input_text_excludes_label_fields():
    # Registry review sentences intentionally name the concern (the classification
    # signal). The leakage guarantee checked here is that no label-side field —
    # CWE identifier, OWASP class token or remediation guidance — reaches the input.
    records = dataset.build_records()
    for record in records:
        assert record["expected_remediation"] not in record["input_text"]
        assert not record["cwe"] or record["cwe"] not in record["input_text"]
        assert not record["owasp"] or record["owasp"] not in record["input_text"]


def test_baseline_detects_documented_conditions():
    record = {"example_id": "VA-INJ-01",
              "input_text": "Endpoint: GET /api/products\nReview request: Review GET /api/products "
                            "for sql injection.\nReported concern: rows could change."}
    result = baseline.predict(record)
    assert result["family"] == "injection" and result["ok"] and not result["insufficient_evidence"]
    assert result["evidence_refs"] == ["rule:sql injection"]


def test_baseline_reports_insufficient_evidence_without_match():
    record = {"example_id": "X", "input_text": "Endpoint: GET /health\nReview request: none\n"
                                              "Reported concern: nothing documented."}
    result = baseline.predict(record)
    assert result["family"] is None and result["insufficient_evidence"]


def test_baseline_resolves_ambiguous_api_authorization_text_to_api_family():
    record = {"example_id": "VA-API-01",
              "input_text": "Review GET /api/orders for api broken object-level authorization."}
    result = baseline.predict(record)
    assert result["family"] == "api-security"


def test_baseline_never_claims_cwe_or_severity():
    record = {"example_id": "VA-XSS-01",
              "input_text": "Review GET / for reflected xss."}
    result = baseline.predict(record)
    assert result["cwe"] is None and result["severity"] is None


def run_all():
    failures = 0
    for name, function in sorted(globals().items()):
        if name.startswith("test_") and callable(function):
            try:
                function()
                print(f"PASS {name}")
            except AssertionError as exc:
                failures += 1
                print(f"FAIL {name}: {exc}")
    return failures


if __name__ == "__main__":
    raise SystemExit(1 if run_all() else 0)
