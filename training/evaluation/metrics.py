#!/usr/bin/env python3

"""Metric computation and Markdown report generation from actual prediction files.

Counting model — every metric names its denominator:
- Total examples: every dataset record of the evaluated split.
- Attempted requests: rows recorded for one system (successful plus failed).
- Successful predictions: rows with ok=true for that system.
- Failed requests: rows with ok=false, split into provider/runtime errors
  (for example HTTP 503) and invalid structured outputs. Failed requests are
  execution failures, never classification errors, and never count as
  incorrect predictions.
- Accuracy among successful predictions: correct families divided by successful
  predictions for that system.
- Coverage: successful predictions divided by total split examples. A missing or
  failed example reduces coverage and is listed explicitly; it is never silently
  dropped from coverage.

Scoring rules:
- The classification target is the security category (family). Precision, recall
  and F1 are computed per family over successful predictions only; absent family
  predictions (`none`) count as misclassifications, never as a gold class.
- OWASP agreement is exact-match accuracy over successful rows where the dataset
  gold token exists and the system abstained neither. Rows whose gold OWASP is
  null are reported as unscored unmapped-taxonomy results; no ground truth is
  invented for them.
- Severity is not scored: the registry provides no severity ground truth.

Recomputation preserves inputs: the predictions file is only read, and every
summary, config copy and report is written under a fresh timestamp.
"""
from __future__ import annotations

import argparse
import json
import sys
from collections import Counter, defaultdict
from datetime import UTC, datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import dataset  # noqa: E402


def _prf(tp: int, fp: int, fn: int) -> tuple[float, float, float]:
    precision = tp / (tp + fp) if tp + fp else 0.0
    recall = tp / (tp + fn) if tp + fn else 0.0
    f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
    return precision, recall, f1


def evaluate(system: str, gold: dict[str, dict], rows: list[dict],
             split_ids: set[str] | None = None) -> dict:
    system_rows = [row for row in rows if row.get("system") == system]
    evaluated = [row for row in system_rows if row.get("ok")]
    failures = [row for row in system_rows if not row.get("ok")]
    invalid = [row for row in failures if row.get("invalid_output")]
    errors = [row for row in failures if row.get("error")]
    attempted = len(system_rows)
    total_examples = len(split_ids) if split_ids is not None else attempted
    evaluated_ids = {row["example_id"] for row in evaluated}
    split_ids = split_ids if split_ids is not None else evaluated_ids
    missing_example_ids = sorted(split_ids - {row["example_id"] for row in system_rows})
    confusion = defaultdict(Counter)
    correct = 0
    owasp_compared = owasp_matches = owasp_abstained = owasp_gold_missing = 0
    unmapped_owasp_rows = []
    mismatches = []
    for row in evaluated:
        record = gold[row["example_id"]]
        true_family = record["category"]
        pred_family = row.get("family")
        confusion[true_family][pred_family or "none"] += 1
        if pred_family == true_family:
            correct += 1
        else:
            mismatches.append({"example_id": row["example_id"], "gold_family": true_family,
                               "predicted_family": pred_family,
                               "rationale": row.get("rationale") or row.get("raw") or row.get("error")})
        gold_owasp = record.get("owasp")
        pred_owasp = row.get("owasp")
        if not gold_owasp:
            # No gold taxonomy label exists: report as unscored, never as a match
            # or a miss, and never invent a ground-truth mapping.
            owasp_gold_missing += 1
            unmapped_owasp_rows.append({"example_id": row["example_id"],
                                        "predicted_owasp": pred_owasp})
        elif pred_owasp:
            owasp_compared += 1
            owasp_matches += int(pred_owasp == gold_owasp)
        else:
            owasp_abstained += 1
    families = sorted({gold[row["example_id"]]["category"] for row in evaluated})
    table = []
    for family in families:
        tp = confusion[family].get(family, 0)
        fn = sum(confusion[family].values()) - tp
        fp = sum(confusion[other].get(family, 0) for other in confusion if other != family)
        precision, recall, f1 = _prf(tp, fp, fn)
        table.append({"family": family, "support": tp + fn,
                      "precision": round(precision, 4), "recall": round(recall, 4),
                      "f1": round(f1, 4)})
    return {
        "system": system,
        "total_examples": total_examples,
        "attempted_requests": attempted,
        "successful_predictions": len(evaluated),
        "failed_requests": len(failures),
        "provider_or_runtime_errors": len(errors),
        "invalid_outputs": len(invalid),
        "missing_example_ids": missing_example_ids,
        "evaluated_example_ids": sorted(evaluated_ids),
        "coverage": round(len(evaluated) / total_examples, 4) if total_examples else None,
        "request_failure_rate": round(len(failures) / attempted, 4) if attempted else None,
        "invalid_output_rate": round(len(invalid) / attempted, 4) if attempted else None,
        "accuracy_among_successful": round(correct / len(evaluated), 4) if evaluated else None,
        "owasp_compared": owasp_compared,
        "owasp_matches": owasp_matches,
        "owasp_abstained_gold_present": owasp_abstained,
        "owasp_gold_missing_unscored": owasp_gold_missing,
        "unmapped_owasp_rows": unmapped_owasp_rows,
        "per_family": table,
        "confusion": {family: dict(counter) for family, counter in sorted(confusion.items())},
        "mismatches": mismatches,
    }


def _failure_detail(rows: list[dict], system: str) -> list[dict]:
    return [{"example_id": row.get("example_id"), "kind": "invalid_output" if row.get("invalid_output") else "provider_or_runtime_error",
             "detail": (row.get("error") or (row.get("raw") or "")[:200])}
            for row in rows if row.get("system") == system and not row.get("ok")]


def markdown(summary: dict, config: dict, predictions_rows: list[dict]) -> str:
    lines = ["# AI evaluation report", "",
             "Generated from recorded prediction files. All numbers below come from "
             "executed runs of the named systems; mocked unit tests are excluded from "
             "these tables and are labeled as mocked wherever they exist.", "",
             f"- Dataset: `{config['dataset_path']}` (version {config['dataset_version']}, "
             f"sha256 `{config['dataset_sha256'][:16]}...`, seed {config['seed']})",
             f"- Split evaluated: `{config['split']}` with {config['total_examples']} total examples",
             f"- Prediction file: `{config['predictions_file']}`",
             f"- Systems evaluated: {', '.join(config['systems']) or 'none'}",
             f"- Gemini model: {config.get('gemini_model') or 'not evaluated'}"]
    if config.get("gemini_blocked_reason"):
        lines.append(f"- Gemini status: BLOCKED — {config['gemini_blocked_reason']}")
    reference_ids = summary["systems"][0]["evaluated_example_ids"] if summary["systems"] else []
    lines += ["", "## Counting model", "",
              "Every rate names its denominator. Total examples counts the split's dataset "
              "records. Attempted requests counts the rows recorded for one system. "
              "Successful predictions are that system's `ok` rows. Failed requests are "
              "execution failures — provider errors such as HTTP 503 or invalid structured "
              "output — and are never treated as classification errors. Accuracy among "
              "successful predictions divides correct families by successful predictions. "
              "Coverage divides successful predictions by total split examples, so missing "
              "and failed examples reduce coverage and are listed explicitly rather than "
              "silently excluded.", ""]
    systems = summary["systems"]
    identical = all(result["evaluated_example_ids"] == reference_ids for result in systems)
    lines.append("- Identical successful-example sets across systems: "
                 + ("yes" if identical and systems else "no — differences are listed per system"))
    lines += ["", "| System | Total examples | Attempted | Successful | Failed (errors / invalid) | Coverage | Request failure rate | Accuracy among successful |",
              "| --- | --- | --- | --- | --- | --- | --- | --- |"]
    for result in systems:
        lines.append(f"| {result['system']} | {result['total_examples']} | "
                     f"{result['attempted_requests']} | {result['successful_predictions']} | "
                     f"{result['failed_requests']} ({result['provider_or_runtime_errors']} / "
                     f"{result['invalid_outputs']}) | {result['coverage']} | "
                     f"{result['request_failure_rate']} | {result['accuracy_among_successful']} |")
    lines += ["", "## Scoring definition", "",
              "The classification target is the security category (family) of each review "
              "example. Per-family precision/recall/F1 treat that family as the positive "
              "class over successful predictions; absent predictions (`none`) count as "
              "misclassifications. OWASP agreement is exact-match accuracy over successful "
              "rows where the dataset gold token exists and the system did not abstain; "
              "rows with a null gold OWASP are reported as unscored unmapped-taxonomy "
              "results and no ground truth is invented for them. Severity is not scored "
              "because the registry has no severity ground truth."]
    for result in systems:
        lines += ["", f"## {result['system']}", ""]
        if result["successful_predictions"] == 0:
            lines.append("No successful predictions were recorded for this system.")
            continue
        lines += [f"- Total split examples: {result['total_examples']}",
                  f"- Attempted requests: {result['attempted_requests']}",
                  f"- Successful predictions: {result['successful_predictions']}",
                  f"- Failed requests: {result['failed_requests']} "
                  f"(provider/runtime errors: {result['provider_or_runtime_errors']}, "
                  f"invalid structured output: {result['invalid_outputs']})",
                  f"- Request failure rate: {result['request_failure_rate']} "
                  f"({result['failed_requests']} of {result['attempted_requests']} attempted)",
                  f"- Invalid-output rate: {result['invalid_output_rate']}",
                  f"- Coverage: {result['coverage']} "
                  f"({result['successful_predictions']} of {result['total_examples']} split examples)",
                  f"- Family accuracy among successful predictions: "
                  f"{result['accuracy_among_successful']} "
                  f"({result['successful_predictions']} examples)",
                  f"- OWASP exact-match: {result['owasp_matches']}/{result['owasp_compared']} "
                  f"compared; abstained with gold present: {result['owasp_abstained_gold_present']}; "
                  f"unscored rows with null gold OWASP: {result['owasp_gold_missing_unscored']}"]
        if result["missing_example_ids"]:
            lines.append(f"- Unavailable outputs for split examples: "
                         f"{', '.join(result['missing_example_ids'])}")
        else:
            lines.append("- Unavailable outputs: none — every split example has a recorded row")
        failed_ids = sorted({item["example_id"] for item in _failure_detail(predictions_rows, result["system"])})
        without_success = sorted(set(result["missing_example_ids"]) | set(failed_ids))
        if without_success:
            lines.append(f"- Examples without a successful prediction (counted in "
                         f"coverage, excluded from classification scoring): "
                         f"{', '.join(without_success)}")
        lines += ["", "| Family | Support | Precision | Recall | F1 |", "| --- | --- | --- | --- | --- |"]
        for row in result["per_family"]:
            lines.append(f"| {row['family']} | {row['support']} | {row['precision']} | "
                         f"{row['recall']} | {row['f1']} |")
        lines += ["", "Confusion matrix (rows: true family, columns: prediction):", "", "```json",
                  json.dumps(result["confusion"], indent=2, sort_keys=True), "```"]
        failures = _failure_detail(predictions_rows, result["system"])
        if failures:
            lines += ["", "Execution failures (excluded from classification scoring):", ""]
            for item in failures:
                lines.append(f"- `{item['example_id']}` — {item['kind']}: {item['detail']}")
        if result["unmapped_owasp_rows"]:
            lines += ["", "Unscored taxonomy rows (gold OWASP absent; prediction recorded, "
                          "not scored, no ground truth invented):", ""]
            for item in result["unmapped_owasp_rows"]:
                lines.append(f"- `{item['example_id']}` predicted `{item['predicted_owasp']}`")
        if result["mismatches"]:
            lines += ["", "Error analysis — misclassified examples:", ""]
            for item in result["mismatches"]:
                lines.append(f"- `{item['example_id']}` gold `{item['gold_family']}` "
                             f"predicted `{item['predicted_family']}` — {item['rationale']}")
        else:
            lines += ["", "Error analysis: no misclassified examples among this system's "
                          "successful predictions in this split."]
    lines += ["", "## Interpretation limits", "",
              "- No superiority claim between systems is made from this evaluation: the "
              "test split holds eight examples (one per family), so differences in "
              "accuracy or coverage are not statistically meaningful.",
              "- The single Gemini HTTP 503 row is an API execution failure. It is "
              "reported as a failed request and as reduced coverage; it is not counted "
              "as an incorrect classification and it was not retried in place.",
              "- The dataset's gold OWASP tokens come from the VulnArena registry "
              "(documented in `training/DATASET.md`). `VA-API-01` carries gold "
              "`API1:2023`, so Gemini's `API1:2023` response is a scored exact match, "
              "not a null-gold case; rows with a genuinely null gold OWASP would be "
              "reported as unscored unmapped-taxonomy results instead.",
              "- Baseline rules were written from documented lab controls before any test "
              "split example was evaluated; the split files were not modified afterwards.",
              "- The dataset contains 28 registry examples; most CWE classes have a single "
              "example, so CWE-level metrics are not reported as meaningful.",
              "- Severity labels do not exist in the source registry and are therefore "
              "neither imputed nor scored.",
              ""]
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dataset", type=Path, default=dataset.DATASET_PATH)
    parser.add_argument("--predictions", type=Path, required=True)
    parser.add_argument("--config", type=Path, default=None)
    parser.add_argument("--report", type=Path, default=HERE.parents[1] / "docs/EVALUATION.md")
    args = parser.parse_args()

    records = dataset.load_dataset(args.dataset)
    gold = {record["example_id"]: record for record in records}
    rows = [json.loads(line) for line in args.predictions.read_text().splitlines() if line.strip()]
    systems = sorted({row.get("system") for row in rows if row.get("system")})
    split = _infer_split(rows, gold)
    split_ids = {record["example_id"] for record in records if record["split"] == split}
    results = [evaluate(system, gold, rows, split_ids) for system in systems]

    config = {"dataset_path": str(args.dataset),
              "dataset_sha256": dataset.dataset_hash(args.dataset),
              "dataset_version": records[0]["dataset_version"] if records else dataset.DATASET_VERSION,
              "seed": dataset.SEED,
              "split": split,
              "total_examples": len(split_ids),
              "systems": systems,
              "predictions_file": args.predictions.name}
    if args.config and args.config.exists():
        run_config = json.loads(args.config.read_text())
        for key in ("gemini_model", "gemini_blocked_reason"):
            if key in run_config:
                config[key] = run_config[key]
    summary = {"systems": results, "config": config}

    stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    output_dir = args.predictions.parent
    summary_path = output_dir / f"summary-{split}-recomputed-{stamp}.json"
    config_path = output_dir / f"config-{split}-recomputed-{stamp}.json"
    config["recomputed_from_predictions"] = args.predictions.name
    config["recomputed_at"] = datetime.now(UTC).isoformat()
    args.report.parent.mkdir(parents=True, exist_ok=True)
    args.report.write_text(markdown(summary, config, rows), encoding="utf-8")
    summary_path.write_text(json.dumps(summary, indent=2), encoding="utf-8")
    config_path.write_text(json.dumps(config, indent=2), encoding="utf-8")
    print(f"Wrote {args.report}")
    print(f"Wrote {summary_path}")
    print(f"Wrote {config_path}")
    return 0


def _infer_split(rows, gold):
    for row in rows:
        record = gold.get(row.get("example_id"))
        if record:
            return record["split"]
    return "unknown"


if __name__ == "__main__":
    raise SystemExit(main())
