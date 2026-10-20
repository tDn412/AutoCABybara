#!/usr/bin/env python3
"""Run the evaluation job on the real CRs through a running server and compare with the previous stored result.

Per CR: job time, stage status, findings by severity before/after, problems after merging by cause, conclusion and CAB chair.
Usage: .venv/bin/python scripts/measure_pipeline.py [--base http://127.0.0.1:8000] [--prefix CR_NORMAL_IP_]
Raw results go to data/benchmarks/pipeline-<timestamp>.json. Costs real LLM calls (per-task review, CR-wide review).
"""
import argparse
import json
import time
import urllib.request
from collections import Counter
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BLOCK = {"BLOCKING", "CRITICAL", "ERROR", "HIGH"}


def call(base, path, body=None, timeout=120, attempts=5):
    """Short timeout and retries: a stuck connection must not stall a run of an hour."""
    data = json.dumps(body).encode() if body is not None else None
    for attempt in range(attempts):
        request = urllib.request.Request(base + path, data=data, method="POST" if body is not None else "GET",
                                         headers={"Host": "127.0.0.1:8000", "Content-Type": "application/json", "X-CAB-Demo": "1"})
        try:
            return json.load(urllib.request.urlopen(request, timeout=timeout))
        except (TimeoutError, OSError):
            if attempt == attempts - 1:
                raise
            time.sleep(5)


def blocking(advisory):
    return sum(f.get("severity") in BLOCK and f.get("origin") != "AUTOCAB_AI" for f in (advisory or {}).get("findings", []))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default="http://127.0.0.1:8000")
    ap.add_argument("--prefix", default="CR_NORMAL_IP_")
    args = ap.parse_args()
    crs = [c["id"] for c in call(args.base, "/api/crs") if c["id"].startswith(args.prefix)]
    rows = []
    path = ROOT / "data" / "benchmarks" / f"pipeline-{datetime.now():%Y%m%d-%H%M%S}.json"
    for cr_id in crs:
        detail = call(args.base, f"/api/crs/{cr_id}")
        before = (detail.get("autocab") or {}).get("latest")
        revision = detail["snapshot"]["source_revision"]
        started = time.time()
        job = call(args.base, f"/api/crs/{cr_id}/autocab/jobs", {"source_revision": revision, "rerun": True})
        while job["status"] in ("QUEUED", "RUNNING") and time.time() - started < 3600:
            time.sleep(5)
            job = call(args.base, f"/api/crs/{cr_id}/autocab/jobs/{job['job_id']}")
        seconds = round(time.time() - started)
        advisory = job.get("advisory") or {}
        ev = advisory.get("evaluation") or {}
        row = {
            "cr_id": cr_id, "status": job["status"], "seconds": seconds,
            "before": {"engine": (before or {}).get("evaluation_versions", {}).get("engine"), "findings": len((before or {}).get("findings", [])),
                       "blocking": blocking(before), "severity": dict(Counter(f.get("severity") for f in (before or {}).get("findings", [])))} if before else None,
            "after": {"findings": len(advisory.get("findings", [])), "blocking": blocking(advisory),
                      "severity": dict(Counter(f.get("severity") for f in advisory.get("findings", [])))},
            "stages": {s["stage"]: [s["status"], s["evaluated_units"], s["eligible_units"], s.get("reasons", [])[:2]] for s in advisory.get("stages", [])},
            "steps": [{k: s[k] for k in ("id", "coverage", "counts")} | {"problems": len(s["problems"])} for s in ev.get("steps", [])],
            "problems": [{k: p[k] for k in ("key", "title", "level", "steps", "count", "sources", "demo_data")} for p in ev.get("problems", [])],
            "conclusion": ev.get("conclusion"),
        }
        rows.append(row)
        c = row["conclusion"] or {}
        print(f"{cr_id[-6:]} {row['status']:8} {seconds:5}s  blocking {row['before']['blocking'] if row['before'] else '-'}->{row['after']['blocking']}"
              f"  problems {len(row['problems'])} (block {c.get('counts', {}).get('block')}, AI-only {c.get('counts', {}).get('ai_only')})"
              f"  -> {c.get('label')} | {(c.get('chair') or {}).get('label')}", flush=True)
        path.write_text(json.dumps(rows, ensure_ascii=False, indent=1), encoding="utf-8")  # after every CR: a long run may be cut
    print("raw:", path)


if __name__ == "__main__":
    main()
