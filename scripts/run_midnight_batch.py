#!/usr/bin/env python3
"""Run the idempotent CAB batch once or continuously at Bangkok midnight."""

from __future__ import annotations

import argparse
from datetime import date, datetime, time, timedelta
import json
import os
import time as wall_time
from urllib.request import Request, urlopen
from zoneinfo import ZoneInfo


TZ = ZoneInfo("Asia/Bangkok")


def run_once(api_url: str, batch_date: date, statuses: list[str], dry_run: bool) -> dict:
    payload = json.dumps({"batch_date": batch_date.isoformat(), "include_statuses": statuses, "dry_run": dry_run}).encode()
    request = Request(f"{api_url.rstrip('/')}/api/batches/run", data=payload, headers={"Content-Type": "application/json"}, method="POST")
    with urlopen(request, timeout=30) as response:
        return json.loads(response.read().decode())


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--api-url", default=os.getenv("API_URL", "http://localhost:8000"))
    parser.add_argument("--date", type=date.fromisoformat, help="Batch date; defaults to tomorrow in Asia/Bangkok")
    parser.add_argument("--include-statuses", default=os.getenv("BATCH_INCLUDE_STATUSES", "SUBMITTED,PENDING"))
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--once", action="store_true", help="Run immediately instead of waiting for midnight")
    args = parser.parse_args()
    statuses = [item.strip().upper() for item in args.include_statuses.split(",") if item.strip()]
    if args.once or args.date:
        batch_date = args.date or (datetime.now(TZ).date() + timedelta(days=1))
        print(json.dumps(run_once(args.api_url, batch_date, statuses, args.dry_run), indent=2))
        return
    while True:
        now = datetime.now(TZ)
        next_midnight = datetime.combine(now.date() + timedelta(days=1), time.min, tzinfo=TZ)
        wall_time.sleep(max(1, (next_midnight - now).total_seconds()))
        batch_date = datetime.now(TZ).date()
        try:
            print(json.dumps(run_once(args.api_url, batch_date, statuses, args.dry_run), indent=2), flush=True)
        except Exception as error:
            print(json.dumps({"status": "ERROR", "error": str(error)}), flush=True)


if __name__ == "__main__":
    main()
