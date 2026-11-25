#!/usr/bin/env python3
"""A/B test of the MOP step-annotation request settings against the current configuration.

Runs the real annotator (app.parsers.package_llm) on contiguous windows of one CR's MOP with different chunk sizes,
with/without "thinking" and JSON mode, then compares each variant with the baseline. The baseline is run twice:
the disagreement between those two runs is the noise floor a variant has to stay within.
Usage: .venv/bin/python scripts/experimental/ab_mop_annotation.py CR_ID [--windows 22:54,70:102,230:262]
Raw results go to data/benchmarks/ab-mop-<timestamp>.json. Costs real LLM calls.
"""
import argparse
import json
import sqlite3
import sys
import time
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from app.llm import gateway  # noqa: E402
from app.parsers import package_llm  # noqa: E402

# name -> (chunk size, thinking, JSON mode); A is the configuration in production today.
VARIANTS = {
    "A": (16, True, True),
    "A2": (16, True, True),
    "B": (6, True, True),
    "C": (16, False, False),
    "D": (6, False, False),
}
RULE_PHASE = {"before": "PRE_CHECK", "change": "EXECUTE", "after": "POST_CHECK", "rollback": "ROLLBACK"}


def load_steps(cr_id):
    db = sqlite3.connect(ROOT / "data" / "advisor.db")
    row = db.execute("select payload from snapshots where source_cr_id = ? order by created_at desc limit 1", (cr_id,)).fetchone()
    if not row:
        sys.exit(f"No snapshot for {cr_id}")
    steps = [s for script in json.loads(row[0])["parsed"]["scripts"] for s in script["steps"] if s.get("uid") and s.get("command")]
    return [{"source_ref": s["uid"], "phase": s.get("phase"), "description": s.get("action") or s.get("task_name") or "",
             "command": s["command"], "expected_output": s.get("expected", "")} for s in steps]


def run_variant(commands, chunk, thinking, json_mode):
    original = package_llm.post_json

    def post(client, url, *, headers, payload, progress=None, attempts=3):
        payload = dict(payload)
        if not thinking:
            payload.pop("thinking", None)
        if not json_mode:
            payload.pop("response_format", None)
        return original(client, url, headers=headers, payload=payload, progress=progress, attempts=attempts)

    package_llm.CHUNK_SIZE, package_llm.post_json = chunk, post
    before = gateway.STATS.snapshot()
    started = time.monotonic()
    try:
        result = package_llm.annotate_package_steps(commands)
    finally:
        package_llm.CHUNK_SIZE, package_llm.post_json = 16, original
    after = gateway.STATS.snapshot()
    return {
        "seconds": round(time.monotonic() - started, 1),
        "requests": after["requests"] - before["requests"], "failed": after["failed"] - before["failed"],
        "retries": after["retries"] - before["retries"], "tokens": after["tokens"] - before["tokens"],
        "annotated": result.annotated_steps, "total": result.total_steps, "warnings": result.warnings,
        "annotations": {a.source_ref: {"action_kind": a.action_kind, "phase": a.phase_suggestion} for a in result.annotations},
    }


def agreement(left, right, key):
    shared = [ref for ref in left if ref in right]
    return (sum(left[ref][key] == right[ref][key] for ref in shared) / len(shared), len(shared)) if shared else (None, 0)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("cr_id")
    parser.add_argument("--windows", default="22:54,70:102,230:262")
    parser.add_argument("--variants", default=",".join(VARIANTS))
    args = parser.parse_args()
    steps = load_steps(args.cr_id)
    sample = [step for window in args.windows.split(",") for step in steps[slice(*map(int, window.split(":")))]]
    rule_phase = {s["source_ref"]: {"phase": RULE_PHASE.get(s["phase"])} for s in sample}
    print(f"{args.cr_id}: {len(sample)} steps in windows {args.windows}")
    results = {}
    for name in args.variants.split(","):
        chunk, thinking, json_mode = VARIANTS[name]
        windows = [steps[slice(*map(int, w.split(":")))] for w in args.windows.split(",")]
        # each window is annotated separately so chunks never join unrelated parts of the MOP
        parts = [run_variant(window, chunk, thinking, json_mode) for window in windows]
        merged = {"seconds": sum(p["seconds"] for p in parts), "annotations": {k: v for p in parts for k, v in p["annotations"].items()},
                  "warnings": [w for p in parts for w in p["warnings"]]}
        for key in ("requests", "failed", "retries", "tokens", "annotated", "total"):
            merged[key] = sum(p[key] for p in parts)
        results[name] = merged
        print(f"  {name}: chunk={chunk} thinking={thinking} json={json_mode} -> {merged['annotated']}/{merged['total']} annotated, "
              f"{merged['requests']} requests, {merged['failed']} failed, {merged['retries']} retries, {merged['seconds']:.0f} s, {merged['tokens']} tokens")
    base = results.get("A", {}).get("annotations", {})
    print("\nvariant  coverage  kind=A  phase=A  phase=parser  (n shared with A)")
    for name, r in results.items():
        kind, n = agreement(r["annotations"], base, "action_kind")
        phase, _ = agreement(r["annotations"], base, "phase")
        parser_phase, _ = agreement(r["annotations"], rule_phase, "phase")
        fmt = lambda x: "  —  " if x is None else f"{x:5.1%}"  # noqa: E731
        print(f"{name:7}  {r['annotated'] / r['total']:7.1%}  {fmt(kind)}  {fmt(phase)}  {fmt(parser_phase):>11}  ({n})")
        r["agreement"] = {"action_kind_vs_A": kind, "phase_vs_A": phase, "phase_vs_parser": parser_phase, "shared_with_A": n}
    out = ROOT / "data" / "benchmarks" / f"ab-mop-{datetime.now():%Y%m%d-%H%M%S}.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps({"cr_id": args.cr_id, "windows": args.windows, "variants": {k: list(v) for k, v in VARIANTS.items()},
                               "results": results}, ensure_ascii=False, indent=1))
    print(f"\nRaw results: {out}")


if __name__ == "__main__":
    main()
