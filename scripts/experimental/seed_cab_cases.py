#!/usr/bin/env python3
"""Load the sample CAB cases (parser-shaped CRs + confirmed review inputs) into the CR registry.

Usage: .venv/bin/python scripts/experimental/seed_cab_cases.py [--db PATH]
Safe to re-run. Stop writers first if the DB is in use by another process you don't control.
"""
import argparse
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from app.cr.repository import CRRepository  # noqa: E402
from app.samples.cab_cases import CASES, seed  # noqa: E402


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--db", default=os.getenv("AUTOCAB_CR_DB", str(ROOT / "data" / "autocab.db")))
    args = parser.parse_args()
    done = seed(CRRepository(Path(args.db)))
    print(f"Seeded {len(done)}/{len(CASES)} sample CRs into {args.db}")
    for case in CASES:
        print(f"  {case.cr_id:34} {case.summary}")


if __name__ == "__main__":
    main()
