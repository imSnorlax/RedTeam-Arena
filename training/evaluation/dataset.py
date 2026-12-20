"""Dataset schema, deterministic builder and validation for the Arena AI evaluation.

Labels come only from the VulnArena scenario registry (its own protected
implementations and lab tests). No vulnerability or outcome is invented here.
Feature text deliberately excludes the scenario title, remediation, CWE and OWASP
fields, because those fields are the labels being predicted.
"""
from __future__ import annotations

import hashlib
import json
import random
from pathlib import Path

SEED = 20261221
DATASET_VERSION = "1.0.0"
REPO_ROOT = Path(__file__).resolve().parents[2]
REGISTRY_PATH = REPO_ROOT / "training/vulnarena/shop/scenarios.json"
DATASET_PATH = REPO_ROOT / "training/evaluation/dataset.jsonl"

FAMILY_NAMES = {
    "INJ": "injection", "XSS": "xss", "AC": "access-control", "AUTH": "authentication",
    "SRV": "server-side", "CONF": "misconfiguration", "CRYPT": "cryptography",
    "API": "api-security",
}
ALLOWED_SPLITS = ("train", "dev", "test")
# Positional assignment inside each family after seeding shuffle:
# positions 0 and 3 -> train, position 1 -> dev, position 2 -> test.
POSITION_SPLIT = ("train", "dev", "test", "train")


def _family(scenario_id: str) -> str:
    parts = scenario_id.split("-")
    if len(parts) != 3 or parts[1] not in FAMILY_NAMES:
        raise ValueError(f"Unrecognized scenario identifier: {scenario_id}")
    return FAMILY_NAMES[parts[1]]


def input_text(row: dict) -> str:
    return (f"Endpoint: {row['endpoint']}\n"
            f"Review request: {row['review']}\n"
            f"Reported concern: {row['impact']}")


def build_records() -> list[dict]:
    registry = json.loads(REGISTRY_PATH.read_text())
    if not isinstance(registry, list) or not registry:
        raise ValueError("The VulnArena scenario registry is empty or malformed.")
    records = []
    for row in registry:
        records.append({
            "example_id": row["id"],
            "scenario_name": row["title"],
            "category": _family(row["id"]),
            "cwe": row.get("cwe"),
            "owasp": row.get("owasp"),
            "endpoint": row["endpoint"],
            "input_text": input_text(row),
            "expected_observation": row["impact"],
            "expected_remediation": row["remediation"],
            "ground_truth_explanation": row["validation"],
            "severity": None,  # The registry carries no severity label; never invented.
            "kind": row["kind"],
            "source": "vulnarena-registry",
            "dataset_version": DATASET_VERSION,
        })
    return records


def assign_splits(records: list[dict], seed: int = SEED) -> list[dict]:
    """Deterministic, family-stratified positional split recorded with the seed."""
    by_family: dict[str, list[dict]] = {}
    for record in records:
        by_family.setdefault(record["category"], []).append(record)
    rng = random.Random(seed)
    for family, rows in by_family.items():
        rows.sort(key=lambda item: item["example_id"])
        rng.shuffle(rows)
        for position, record in enumerate(rows):
            record["split"] = POSITION_SPLIT[position % len(POSITION_SPLIT)]
    return records


def validate(records: list[dict]) -> list[str]:
    problems = []
    ids = [record["example_id"] for record in records]
    if len(ids) != len(set(ids)):
        problems.append("Duplicate example identifiers.")
    required = {"example_id", "scenario_name", "category", "endpoint", "input_text",
                "expected_observation", "expected_remediation", "ground_truth_explanation",
                "split"}
    splits: dict[str, set[str]] = {name: set() for name in ALLOWED_SPLITS}
    labels = {"cwe", "owasp", "expected_remediation", "scenario_name"}
    for record in records:
        missing = required - record.keys()
        if missing:
            problems.append(f"{record.get('example_id')}: missing fields {sorted(missing)}")
            continue
        if record["split"] not in ALLOWED_SPLITS:
            problems.append(f"{record['example_id']}: invalid split {record['split']}")
        if not record["input_text"].strip():
            problems.append(f"{record['example_id']}: empty input text")
        for label in labels:
            if isinstance(record.get(label), str) and record[label] and record[label] in record["input_text"]:
                problems.append(f"{record['example_id']}: label leakage of {label} into input text")
        splits[record["split"]].add(record["example_id"])
    for first in ALLOWED_SPLITS:
        for second in ALLOWED_SPLITS:
            if first < second and splits[first] & splits[second]:
                problems.append(f"Splits {first} and {second} share examples.")
    if not splits["test"]:
        problems.append("The test split is empty.")
    families = {record["category"] for record in records if record["split"] == "test"}
    if len(families) < 6:
        problems.append("The test split covers fewer than six category families.")
    return problems


def dataset_hash(path: Path = DATASET_PATH) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def write_dataset(path: Path = DATASET_PATH) -> dict:
    records = assign_splits(build_records())
    problems = validate(records)
    if problems:
        raise SystemExit("Dataset validation failed:\n" + "\n".join(problems))
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as handle:
        for record in records:
            handle.write(json.dumps(record, ensure_ascii=False) + "\n")
    return statistics(records)


def statistics(records: list[dict]) -> dict:
    counts: dict[str, int] = {}
    by_category: dict[str, dict[str, int]] = {}
    for record in records:
        counts[record["split"]] = counts.get(record["split"], 0) + 1
        per_split = by_category.setdefault(record["category"], {})
        per_split[record["split"]] = per_split.get(record["split"], 0) + 1
    return {"total": len(records), "by_split": counts, "by_category_and_split": by_category,
            "seed": SEED, "dataset_version": DATASET_VERSION}


def load_dataset(path: Path = DATASET_PATH) -> list[dict]:
    records = [json.loads(line) for line in path.read_text().splitlines() if line.strip()]
    problems = validate(records)
    if problems:
        raise SystemExit("Dataset validation failed:\n" + "\n".join(problems))
    return records
