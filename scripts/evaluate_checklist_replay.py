"""Validate or evaluate local captured observations for a checklist workbook."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.advisor.test_evaluation_store import EvaluationStore  # noqa: E402
from app.advisor.test_replay import ReplayManifest, prepare_replay, run_replay  # noqa: E402


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("workbook", type=Path)
    parser.add_argument("manifest", type=Path)
    parser.add_argument("--cr-id", required=True)
    parser.add_argument("--evaluate", action="store_true", help="Call the configured LLM and store assessments")
    parser.add_argument("--db", type=Path, default=Path(__file__).resolve().parents[1] / "data" / "test_evaluations.db")
    args = parser.parse_args()
    manifest = ReplayManifest.model_validate_json(args.manifest.read_text(encoding="utf-8"))
    selected = prepare_replay(args.workbook, manifest, cr_id=args.cr_id)
    if args.evaluate:
        saved = run_replay(args.workbook, manifest, cr_id=args.cr_id,
                           store=EvaluationStore(args.db))
        output = [{"source": row.source, "evaluation_id": item.evaluation_id,
                   "status": item.result.status, "verdict": item.result.verdict}
                  for (_, row), item in zip(selected, saved)]
    else:
        output = [{"source": row.source, "captures": len(row.captures)} for _, row in selected]
    print(json.dumps({"source_sha256": hashlib.sha256(args.workbook.read_bytes()).hexdigest(),
                      "rows": output}, ensure_ascii=False, indent=2))
