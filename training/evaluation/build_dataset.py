#!/usr/bin/env python3
"""Build (and validate) the Arena evaluation dataset from the VulnArena registry.

Usage:
    python3 training/evaluation/build_dataset.py          # rebuild + validate + print statistics
    python3 training/evaluation/build_dataset.py --check  # validate the existing file only
Exit status is non-zero when validation fails.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import dataset  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true",
                        help="Only validate the existing dataset file.")
    args = parser.parse_args()
    if args.check:
        records = dataset.load_dataset()
        stats = dataset.statistics(records)
    else:
        stats = dataset.write_dataset()
    print(json.dumps(stats, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
