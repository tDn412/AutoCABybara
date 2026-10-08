"""Run a reviewed JSON case set through the contextual test evaluator.

Usage: .venv/bin/python scripts/evaluate_contextual_tests.py cases.json
The supplied case set must contain {"cases": [{"id", "expected_verdict", "input"}]}.
Synthetic cases are only a transport/prompt smoke check, not an acceptance corpus.
"""
from __future__ import annotations

import argparse
import json
from collections import Counter
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.advisor.test_evaluation import EvaluationInput, evaluate_test  # noqa: E402


def run(path: Path, limit: int | None = None, repeats: int = 1) -> dict:
    if repeats < 1:
        raise ValueError("repeats must be at least 1")
    data = json.loads(path.read_text(encoding="utf-8"))
    cases = data["cases"][:limit]
    rows = []
    for case in cases:
        source = EvaluationInput.model_validate(case["input"])
        for run_number in range(1, repeats + 1):
            result = evaluate_test(source)
            rows.append({"id": case["id"], "run": run_number,
                         "expected": case["expected_verdict"],
                         "verdict": result.verdict, "status": result.status,
                         "reason": result.reason, "model": result.model,
                         "prompt_version": result.prompt_version})
    decided = [row for row in rows if row["verdict"] in {"PASS", "FAIL"}]
    by_id = {case["id"]: {row["verdict"] for row in rows if row["id"] == case["id"]}
             for case in cases}
    return {"cases": rows, "total": len(cases), "runs": len(rows),
            "verdict_counts": dict(Counter(row["verdict"] for row in rows)),
            "status_counts": dict(Counter(row["status"] for row in rows)),
            "confusion": {expected: dict(Counter(row["verdict"] for row in rows
                                             if row["expected"] == expected))
                          for expected in ("PASS", "FAIL", "INCONCLUSIVE")},
            "decided_accuracy": sum(row["verdict"] == row["expected"] for row in decided) / len(decided) if decided else None,
            "false_passes": [row["id"] for row in rows if row["verdict"] == "PASS" and row["expected"] != "PASS"],
            "decided_coverage": len(decided) / len(rows) if rows else None,
            "unstable_case_ids": [case_id for case_id, verdicts in by_id.items() if len(verdicts) > 1]}


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("cases", type=Path)
    parser.add_argument("--limit", type=int)
    parser.add_argument("--repeats", type=int, default=1)
    args = parser.parse_args()
    print(json.dumps(run(args.cases, args.limit, args.repeats), ensure_ascii=False, indent=2))
