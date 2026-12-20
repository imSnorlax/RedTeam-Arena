#!/usr/bin/env python3

"""Metric computation and Markdown report generation from actual prediction files.

Scoring rules:
- The classification target is the security category (family). Precision, recall,
  F1 and accuracy are computed per family over evaluated rows only.
- The positive class for per-family recall is that family; "none"/absent
  predictions count as misclassifications, never as a separate gold class.
- OWASP agreement is reported as exact-match accuracy over rows where both a
  gold label and a non-abstained prediction exist; abstentions are reported.
- Rows with ok=false (provider errors, invalid structured output) are excluded
  from prediction scoring and reported as failure and invalid-output rates.
- Severity is not scored: the registry provides no severity ground truth.

Usage:
    python3 training/evaluation/metrics.py --predictions training/evaluation/results/predictions-test-<stamp>.jsonl
"""
from __future__ import annotations

import argparse
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import dataset  # noqa: E402


def _prf(tp: int, fp: int, fn: int) -> tuple[float, float, float]:
    precision = tp / (tp + fp) if tp + fp else 0.0
    recall = tp / (tp + fn) if tp + fn else 0.0
    f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
    return precision, recall, f1


def evaluate(system: str, gold: dict[str, dict], rows: list[dict]) -> dict:
    evaluated = [row for row in rows if row.get("system") == system and row.get("ok")]
    failures = [row for row in rows if row.get("system") == system and not row.get("ok")]
    invalid = [row for row in failures if row.get("invalid_output")]
    errors = [row for row in failures if row.get("error")]
    confusion = defaultdict(Counter)
    evaluated_ids = {row["example_id"] for row in evaluated}
    correct = 0
    owasp_compared = owasp_matches = owasp_abstained = 0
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
        if gold_owasp and pred_owasp:
            owasp_compared += 1
            owasp_matches += int(pred_owasp == gold_owasp)
        elif gold_owasp and pred_owasp is None:
            owasp_abstained += 1
    families = sorted({record["category"] for record in gold.values()
                       if record["example_id"] in evaluated_ids})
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
        "evaluated": len(evaluated),
        "failures": len(failures),
        "errors": len(errors),
        "invalid_outputs": len(invalid),
        "accuracy": round(correct / len(evaluated), 4) if evaluated else None,
        "owasp_compared": owasp_compared,
        "owasp_matches": owasp_matches,
        "owasp_abstained_gold_present": owasp_abstained,
        "per_family": table,
        "confusion": {family: dict(counter) for family, counter in sorted(confusion.items())},
        "mismatches": mismatches,
        "failure_rate": round(len(failures) / len(rows), 4) if rows else None,
        "invalid_output_rate": round(len(invalid) / len(rows), 4) if rows else None,
    }


def markdown(summary: dict, config: dict) -> str:
    lines = ["# AI evaluation report", "",
             "Generated from recorded prediction files. All numbers below come from "
             "executed runs of the named systems; mocked unit tests are excluded from "
             "these tables and are labeled as mocked wherever they exist.", "",
             f"- Dataset: `{config['dataset_path']}` (version {config['dataset_version']}, "
             f"sha256 `{config['dataset_sha256'][:16]}...`, seed {config['seed']})",
             f"- Split evaluated: `{config['split']}` with {config['examples']} examples",
             f"- Prediction file: `{config['predictions_file']}`",
             f"- Systems evaluated: {', '.join(config['systems']) or 'none'}",
             f"- Gemini model: {config.get('gemini_model') or 'not evaluated'}"]
    if config.get("gemini_blocked_reason"):
        lines.append(f"- Gemini status: BLOCKED — {config['gemini_blocked_reason']}")
    lines += ["", "## Scoring definition", "",
              "The classification target is the security category (family) of each review "
              "example. Per-family precision/recall/F1 treat that family as the positive "
              "class; absent predictions (`none`) count as misclassifications. OWASP "
              "agreement is exact-match accuracy over rows with both a gold label and a "
              "non-abstained prediction. Severity is not scored because the registry has "
              "no severity ground truth."]
    for result in summary["systems"]:
        lines += ["", f"## {result['system']}", ""]
        if result["evaluated"] == 0:
            lines.append("No successful predictions were recorded for this system.")
            continue
        lines += [f"- Evaluated examples: {result['evaluated']}",
                  f"- Failures: {result['failures']} (invalid structured output: "
                  f"{result['invalid_outputs']}, provider/runtime errors: {result['errors']})",
                  f"- Failure rate: {result['failure_rate']}",
                  f"- Invalid-output rate: {result['invalid_output_rate']}",
                  f"- Family accuracy: {result['accuracy']} "
                  f"({result['evaluated']} examples)",
                  f"- OWASP exact-match: {result['owasp_matches']}/{result['owasp_compared']} "
                  f"compared; abstained with gold present: {result['owasp_abstained_gold_present']}",
                  "", "| Family | Support | Precision | Recall | F1 |", "| --- | --- | --- | --- | --- |"]
        for row in result["per_family"]:
            lines.append(f"| {row['family']} | {row['support']} | {row['precision']} | "
                         f"{row['recall']} | {row['f1']} |")
        lines += ["", "Confusion matrix (rows: true family, columns: prediction):", "", "```json",
                  json.dumps(result["confusion"], indent=2, sort_keys=True), "```"]
        if result["mismatches"]:
            lines += ["", "Error analysis — misclassified examples:", ""]
            for item in result["mismatches"]:
                lines.append(f"- `{item['example_id']}` gold `{item['gold_family']}` "
                             f"predicted `{item['predicted_family']}` — {item['rationale']}")
        else:
            lines += ["", "Error analysis: no misclassified examples in this split for this system."]
    lines += ["", "## Limitations", "",
              "- The dataset contains 28 registry examples; most CWE classes have a single "
              "example, so CWE-level metrics are not reported as meaningful.",
              "- The test split holds one example per represented family, so per-family "
              "precision/recall carry a support of one and must be read qualitatively.",
              "- Baseline rules were written from documented lab controls before any test "
              "split example was evaluated; the split files were not modified afterwards.",
              "- Gemini rows are reported only when the provider call succeeded; provider "
              "failures are counted separately and never scored as predictions.",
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
    results = [evaluate(system, gold, rows) for system in systems]

    config = {"dataset_path": str(args.dataset),
              "dataset_sha256": dataset.dataset_hash(args.dataset),
              "dataset_version": records[0]["dataset_version"] if records else dataset.DATASET_VERSION,
              "seed": dataset.SEED,
              "split": rows[0].get("split_marker", _infer_split(rows, gold)),
              "examples": len({row["example_id"] for row in rows if row.get("ok")}),
              "systems": systems,
              "predictions_file": args.predictions.name}
    if args.config and args.config.exists():
        run_config = json.loads(args.config.read_text())
        for key in ("gemini_model", "gemini_blocked_reason", "systems", "examples",
                    "split", "dataset_path", "dataset_sha256"):
            if key in run_config:
                config[key] = run_config[key]
    summary = {"systems": results, "config": config}
    args.report.parent.mkdir(parents=True, exist_ok=True)
    args.report.write_text(markdown(summary, config), encoding="utf-8")
    summary_path = args.predictions.with_name(args.predictions.name.replace("predictions", "summary"))
    summary_path.write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print(f"Wrote {args.report}")
    print(f"Wrote {summary_path}")
    return 0


def _infer_split(rows, gold):
    for row in rows:
        record = gold.get(row.get("example_id"))
        if record:
            return record["split"]
    return "unknown"


if __name__ == "__main__":
    raise SystemExit(main())
