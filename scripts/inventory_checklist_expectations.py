"""Inventory source-backed checklist expectations that need execution captures.

The output is local data for case selection, not a labeled accuracy set.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.parsers.manual_package import parse_document  # noqa: E402


def inventory(paths: list[Path]) -> dict:
    files = sorted({path for root in paths for path in
                    (root.rglob("*") if root.is_dir() else [root])
                    if path.is_file() and path.suffix.lower() == ".xlsx"
                    and "checklist" in path.name.lower()})
    records = []
    skipped = []
    for path in files:
        try:
            doc = parse_document(path, "CHECKLIST")
        except (ValueError, OSError) as error:
            skipped.append({"file": str(path.resolve()), "reason": type(error).__name__})
            continue
        for row in doc["records"]:
            if row.get("expected_state") != "EXTRACTED":
                continue
            records.append({
                "file": str(path.resolve()), "file_sha256": doc["sha256"],
                "source": row["source"], "expected_source": row["expected_source"],
                "uid": row["uid"], "node": row.get("node", ""),
                "action": row.get("action", ""), "command": row.get("command", ""),
                "expected": row.get("expected", ""),
                "actual_state": row.get("actual_state", "UNKNOWN"),
                "capture_status": "NEEDS_CAPTURE",
            })
    return {"files_scanned": len(files), "candidate_rows": len(records),
            "records": records, "skipped": skipped}


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("paths", nargs="+", type=Path)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    result = inventory(args.paths)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Scanned {result['files_scanned']} checklist files; "
          f"saved {result['candidate_rows']} candidate rows; "
          f"skipped {len(result['skipped'])} files.")
