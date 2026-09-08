#!/usr/bin/env python3
"""Measure single-CR API latency at the pilot and stress sizes."""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
import statistics
import time
from urllib.request import Request, urlopen


def request_json(url: str, method: str = "GET", body: dict | None = None) -> dict | list:
    data = json.dumps(body).encode() if body is not None else None
    request = Request(url, data=data, headers={"Content-Type": "application/json"}, method=method)
    with urlopen(request, timeout=60) as response:
        return json.loads(response.read().decode())


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--api-url", default="http://localhost:8000")
    parser.add_argument("--counts", default="20,100,500")
    args = parser.parse_args()
    base = args.api_url.rstrip("/")
    crs = request_json(f"{base}/api/cr")
    if not crs:
        raise SystemExit("No CRs available; seed the graph first")
    template = crs[0]
    report = {"generated_at": datetime.now(timezone.utc).isoformat(), "runs": []}
    for count in [int(item) for item in args.counts.split(",")]:
        durations = []
        failures = 0
        for index in range(count):
            payload = dict(template)
            payload["id"] = f"BENCH-{count:04d}-{index:04d}"
            started = time.perf_counter()
            try:
                request_json(f"{base}/api/impact/analyze", "POST", payload)
            except Exception:
                failures += 1
            durations.append((time.perf_counter() - started) * 1000)
        ordered = sorted(durations)
        report["runs"].append({"count": count, "failures": failures, "p50_ms": round(statistics.median(durations), 2), "p95_ms": round(ordered[max(0, int(len(ordered) * 0.95) - 1)], 2), "max_ms": round(max(durations), 2)})
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
