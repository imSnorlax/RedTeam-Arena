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
import metrics  # noqa: E402


def _gold(ids, families, owasp="A03:2021"):
    return {example_id: {"category": family, "owasp": owasp}
            for example_id, family in zip(ids, families, strict=True)}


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


def test_failure_rate_uses_only_that_systems_attempted_rows():
    # One provider error among eight attempted rows must yield 1/8 = 0.125.
    # The previous denominator counted the other system's rows too (1/16).
    ids = [f"E{i}" for i in range(8)]
    gold = _gold(ids, ["injection"] * 8)
    rows = [{"example_id": i, "system": "baseline", "ok": True, "family": "injection"} for i in ids]
    rows += [{"example_id": i, "system": "gemini", "ok": True, "family": "injection"} for i in ids[:-1]]
    rows.append({"example_id": ids[-1], "system": "gemini", "ok": False,
                  "error": "ServerError: 503 UNAVAILABLE"})
    result = metrics.evaluate("gemini", gold, rows, set(ids))
    assert result["attempted_requests"] == 8
    assert result["provider_or_runtime_errors"] == 1 and result["invalid_outputs"] == 0
    assert result["request_failure_rate"] == 0.125
    assert result["coverage"] == 0.875
    assert result["accuracy_among_successful"] == 1.0
    assert result["failed_requests"] == 1 and result["successful_predictions"] == 7


def test_missing_prediction_reduces_coverage_and_is_listed():
    ids = [f"E{i}" for i in range(4)]
    gold = _gold(ids, ["xss"] * 4)
    rows = [{"example_id": i, "system": "gemini", "ok": True, "family": "xss"} for i in ids[:3]]
    result = metrics.evaluate("gemini", gold, rows, set(ids))
    assert result["total_examples"] == 4 and result["attempted_requests"] == 3
    assert result["coverage"] == 0.75
    assert result["missing_example_ids"] == [ids[3]]
    assert result["request_failure_rate"] == 0.0


def test_api_error_is_execution_failure_not_classification_error():
    ids = ["A", "B"]
    gold = _gold(ids, ["injection", "xss"])
    rows = [{"example_id": "A", "system": "s", "ok": False, "error": "ClientError: 404"},
            {"example_id": "B", "system": "s", "ok": True, "family": "xss"}]
    result = metrics.evaluate("s", gold, rows, set(ids))
    assert result["provider_or_runtime_errors"] == 1
    assert result["mismatches"] == [] and result["accuracy_among_successful"] == 1.0
    assert result["coverage"] == 0.5


def test_invalid_output_counts_as_failure_and_invalid_not_misclassification():
    gold = _gold(["A"], ["injection"])
    rows = [{"example_id": "A", "system": "s", "ok": False,
             "invalid_output": True, "raw": "not json"}]
    result = metrics.evaluate("s", gold, rows, {"A"})
    assert result["invalid_outputs"] == 1 and result["invalid_output_rate"] == 1.0
    assert result["accuracy_among_successful"] is None and result["mismatches"] == []


def test_abstention_is_reported_not_scored_as_match_or_error():
    gold = _gold(["A", "B"], ["injection", "xss"])
    rows = [{"example_id": "A", "system": "s", "ok": True, "family": "injection", "owasp": None},
            {"example_id": "B", "system": "s", "ok": True, "family": "xss", "owasp": "A03:2021"}]
    result = metrics.evaluate("s", gold, rows, {"A", "B"})
    assert result["owasp_compared"] == 1 and result["owasp_matches"] == 1
    assert result["owasp_abstained_gold_present"] == 1


def test_null_gold_owasp_is_unscored_without_inventing_ground_truth():
    gold = {"A": {"category": "misconfiguration", "owasp": None},
            "B": {"category": "xss", "owasp": "A03:2021"}}
    rows = [{"example_id": "A", "system": "s", "ok": True, "family": "misconfiguration",
             "owasp": "API1:2023"},
            {"example_id": "B", "system": "s", "ok": True, "family": "xss", "owasp": None}]
    result = metrics.evaluate("s", gold, rows, {"A", "B"})
    assert result["owasp_gold_missing_unscored"] == 1
    assert result["unmapped_owasp_rows"] == [{"example_id": "A", "predicted_owasp": "API1:2023"}]
    assert result["owasp_compared"] == 0 and result["owasp_matches"] == 0
    assert result["owasp_abstained_gold_present"] == 1


def test_identical_example_sets_are_exposed_for_cross_system_comparison():
    ids = ["A", "B"]
    gold = _gold(ids, ["injection", "xss"])
    rows = [{"example_id": i, "system": "baseline", "ok": True, "family": f} for i, f in zip(ids, ["injection", "xss"], strict=True)]
    rows += [{"example_id": "A", "system": "gemini", "ok": True, "family": "injection"}]
    baseline_result = metrics.evaluate("baseline", gold, rows, set(ids))
    gemini_result = metrics.evaluate("gemini", gold, rows, set(ids))
    assert baseline_result["evaluated_example_ids"] == sorted(ids)
    assert gemini_result["evaluated_example_ids"] == ["A"]
    assert gemini_result["missing_example_ids"] == ["B"]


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
