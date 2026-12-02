#!/usr/bin/env python3
"""Run deterministic, offline checks against a labelled agent-evaluation JSON file.

Input format: [{"case": {...}, "result": {...}}, ...]. This runner does not
call an LLM and is safe to run in CI.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from market_intelligence.evaluation.metrics import evaluate_case  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("dataset", type=Path, help="JSON file containing labelled cases")
    args = parser.parse_args()
    examples = json.loads(args.dataset.read_text(encoding="utf-8"))
    if not isinstance(examples, list) or not examples:
        parser.error("The evaluation file must contain a non-empty JSON array.")

    scores = []
    for example in examples:
        if not isinstance(example, dict) or not isinstance(example.get("case"), dict) or not isinstance(example.get("result"), dict):
            parser.error("Each item must contain object-valued 'case' and 'result' fields.")
        scores.append(evaluate_case(example["case"], example["result"]))

    print(json.dumps(scores, indent=2, ensure_ascii=False))
    passed = sum(score["passed"] for score in scores)
    print(f"\nPassed: {passed}/{len(scores)}")
    return 0 if passed == len(scores) else 1


if __name__ == "__main__":
    raise SystemExit(main())
