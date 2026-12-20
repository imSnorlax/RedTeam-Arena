#!/usr/bin/env python3

"""Reproducible evaluation runner: deterministic baseline vs the Gemini classifier.

Both systems receive the same input text and are scored against the same
ground-truth labels of the designated dataset split. Provider failures are
recorded as failure rows, never scored as predictions and never replaced by
baseline output. The final test split is never used for rule or prompt tuning.

Usage:
    python3 training/evaluation/run_evaluation.py                     # baseline only
    python3 training/evaluation/run_evaluation.py --split dev         # another fixed split
    python3 training/evaluation/run_evaluation.py --with-gemini       # add Gemini when configured

Exit status: 0 on a completed baseline run, 2 when Gemini evaluation was
requested but blocked (missing key or missing SDK), so blocked runs are loud.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time
from datetime import UTC, datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import baseline  # noqa: E402
import dataset  # noqa: E402

GEMINI_OWASP_TOKEN = re.compile(r"^(A\d{2}:\d{4}|API\d{1,2}:\d{4})")


def _normalize_owasp(value):
    """Reduce provider prose to the registry token form without changing meaning."""
    if not isinstance(value, str):
        return None
    match = GEMINI_OWASP_TOKEN.match(value.strip())
    return match.group(1) if match else None

GEMINI_SYSTEM = (
    "You are a security-review classifier. You receive one endpoint review request. "
    "Classify the security category using exactly one of the allowed family values and, "
    "when derivable, the OWASP Top 10 class such as A03:2021 or API1:2023. Return JSON only."
)


def gemini_available() -> tuple[bool, str]:
    key = os.environ.get("GEMINI_API_KEY", "").strip()
    if not key:
        return False, "GEMINI_API_KEY is not set in the environment."
    try:
        import google.genai  # noqa: F401
    except ImportError:
        return False, "The google-genai SDK is not installed in this environment."
    return True, ""


def classify_with_gemini(record: dict, key: str, model: str) -> dict:
    from google.genai import types
    import google.genai as genai

    prompt = (f"Allowed family values: {', '.join(baseline.ALLOWED_FAMILIES)}.\n"
              f"Input:\n{record['input_text']}\n"
              'Return JSON: {"family": "<one allowed value>", "owasp": "<class or null>"}')
    client = genai.Client(api_key=key)
    try:
        response = client.models.generate_content(
            model=model,
            contents=prompt,
            config=types.GenerateContentConfig(
                system_instruction=GEMINI_SYSTEM,
                temperature=0.0,
                response_mime_type="application/json",
            ),
        )
        text = (response.text or "").strip()
        if not text:
            return {"example_id": record["example_id"], "system": "gemini", "ok": False,
                    "invalid_output": True, "error": "The provider returned an empty response."}
        try:
            payload = json.loads(text)
        except ValueError:
            return {"example_id": record["example_id"], "system": "gemini", "ok": False,
                    "invalid_output": True, "raw": text[:400]}
        family = payload.get("family")
        owasp = payload.get("owasp")
        if family not in baseline.ALLOWED_FAMILIES:
            return {"example_id": record["example_id"], "system": "gemini", "ok": False,
                    "invalid_output": True, "raw": text[:400]}
        return {"example_id": record["example_id"], "system": "gemini", "ok": True,
                "family": family, "owasp": _normalize_owasp(owasp), "invalid_output": False}
    except Exception as exc:  # provider, network, parsing and schema failures
        return {"example_id": record["example_id"], "system": "gemini", "ok": False,
                "error": f"{type(exc).__name__}: {str(exc)[:200]}"}
    finally:
        if hasattr(client, "close"):
            client.close()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dataset", type=Path, default=dataset.DATASET_PATH)
    parser.add_argument("--split", choices=dataset.ALLOWED_SPLITS, default="test",
                        help="Dataset split to evaluate; the test split is never used for tuning.")
    parser.add_argument("--with-gemini", action="store_true")
    parser.add_argument("--model", default=os.environ.get("GEMINI_MODEL", "gemini-2.5-flash"))
    parser.add_argument("--output-dir", type=Path, default=HERE / "results")
    args = parser.parse_args()

    records = [row for row in dataset.load_dataset(args.dataset) if row["split"] == args.split]
    if not records:
        print(f"No examples found for split {args.split}.")
        return 2
    args.output_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    predictions_path = args.output_dir / f"predictions-{args.split}-{stamp}.jsonl"
    config_path = args.output_dir / f"config-{args.split}-{stamp}.json"

    rows = []
    for record in records:
        rows.append(baseline.predict(record))

    gemini_blocked_reason = None
    if args.with_gemini:
        available, reason = gemini_available()
        if not available:
            gemini_blocked_reason = reason
        else:
            for record in records:
                started = time.monotonic()
                row = classify_with_gemini(record, os.environ["GEMINI_API_KEY"], args.model)
                row["latency_seconds"] = round(time.monotonic() - started, 3)
                rows.append(row)

    with predictions_path.open("w", encoding="utf-8") as handle:
        for row in rows:
            handle.write(json.dumps(row, ensure_ascii=False) + "\n")

    config = {
        "timestamp": datetime.now(UTC).isoformat(),
        "dataset_path": str(args.dataset),
        "dataset_sha256": dataset.dataset_hash(args.dataset),
        "dataset_version": dataset.DATASET_VERSION,
        "seed": dataset.SEED,
        "split": args.split,
        "examples": len(records),
        "systems": ["baseline"] + (["gemini"] if args.with_gemini and not gemini_blocked_reason else []),
        "gemini_model": args.model if args.with_gemini and not gemini_blocked_reason else None,
        "gemini_blocked_reason": gemini_blocked_reason,
        "predictions_file": predictions_path.name,
    }
    config_path.write_text(json.dumps(config, indent=2), encoding="utf-8")
    print(json.dumps(config, indent=2))
    print(f"Wrote {predictions_path}")
    if args.with_gemini and gemini_blocked_reason:
        print(f"BLOCKED: Gemini evaluation unavailable: {gemini_blocked_reason}")
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
