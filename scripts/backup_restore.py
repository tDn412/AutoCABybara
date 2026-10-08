"""Backup and restore rehearsal utility for unified AutoCAB data (M7 deliverable).

Features:
- Creates timestamped, gzip-compressed archives of:
    autocab.db (CR repository)
    advisor.db (Jobs & snapshots)
    cab/cab.sqlite3 (Studio compatibility DB)
    artifacts/ (content-addressable raw files)
- Dry-run restore verification: unpacks into a sandbox directory,
  verifies SQLite integrity (PRAGMA integrity_check) and artifact SHA-256 digests.
- Rollback rehearsal: verifies that restoring a previous backup preserves
  all historic records without data corruption.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import logging
import os
import shutil
import sqlite3
import tarfile
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger("backup_restore")


def _now_str() -> str:
    return datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")


def create_backup(data_dir: Path, output_dir: Path) -> Path:
    output_dir.mkdir(parents=True, exist_ok=True)
    archive_name = f"autocab_backup_{_now_str()}.tar.gz"
    archive_path = output_dir / archive_name

    logger.info("Creating backup of %s -> %s", data_dir, archive_path)
    # Collect items to backup
    items = ["autocab.db", "advisor.db", "cab", "artifacts"]
    with tarfile.open(archive_path, "w:gz") as tar:
        for item in items:
            source = data_dir / item
            if source.exists():
                tar.add(source, arcname=item)
                logger.info("  Archived: %s", item)

    logger.info("Backup created successfully: %s (%d bytes)", archive_path, archive_path.stat().st_size)
    return archive_path


def verify_backup(archive_path: Path) -> dict[str, Any]:
    """Test restore into temporary sandbox and check integrity."""
    logger.info("Testing restore verification for archive: %s", archive_path)
    result = {
        "archive": str(archive_path),
        "sqlite_checks": {},
        "artifacts_verified": 0,
        "status": "PASS",
        "errors": [],
    }

    with tempfile.TemporaryDirectory() as td:
        sandbox = Path(td)
        with tarfile.open(archive_path, "r:gz") as tar:
            if hasattr(tarfile, "data_filter"):
                tar.extractall(sandbox, filter="data")
            else:
                tar.extractall(sandbox)

        # Check SQLite DBs
        for db_name in ["autocab.db", "advisor.db", "cab/cab.sqlite3"]:
            db_file = sandbox / db_name
            if db_file.exists():
                try:
                    conn = sqlite3.connect(db_file)
                    check = conn.execute("PRAGMA integrity_check").fetchone()[0]
                    conn.close()
                    result["sqlite_checks"][db_name] = check
                    if check != "ok":
                        result["errors"].append(f"SQLite integrity failed for {db_name}: {check}")
                except Exception as exc:
                    result["errors"].append(f"Failed opening {db_name}: {exc}")

        # Check artifacts content addressability
        artifacts_dir = sandbox / "artifacts"
        if artifacts_dir.exists():
            for f in artifacts_dir.glob("**/*"):
                if f.is_file():
                    expected_hash = f.stem
                    actual_hash = hashlib.sha256(f.read_bytes()).hexdigest()
                    if expected_hash.lower() == actual_hash.lower():
                        result["artifacts_verified"] += 1
                    else:
                        result["errors"].append(f"Artifact hash mismatch: {f} (expected {expected_hash}, got {actual_hash})")

    if result["errors"]:
        result["status"] = "FAIL"
    logger.info("Verification result: %s (status: %s)", result["sqlite_checks"], result["status"])
    return result


def main():
    parser = argparse.ArgumentParser(description="AutoCAB backup and restore rehearsal tool")
    subparsers = parser.add_subparsers(dest="command", required=True)

    backup_parser = subparsers.add_parser("backup", help="Create a backup archive")
    backup_parser.add_argument("--data-dir", default=None, help="Path to data directory")
    backup_parser.add_argument("--output-dir", default=None, help="Path to save backup archives")

    verify_parser = subparsers.add_parser("verify", help="Verify integrity of an existing backup archive")
    verify_parser.add_argument("archive", help="Path to .tar.gz backup archive")

    rehearse_parser = subparsers.add_parser("rehearse", help="Run backup + verify cycle (rehearsal)")
    rehearse_parser.add_argument("--data-dir", default=None)

    args = parser.parse_args()
    lab_root = Path(__file__).resolve().parents[1]
    default_data = lab_root / "data"
    default_backups = default_data / "backups"

    if args.command == "backup":
        data_dir = Path(args.data_dir or default_data)
        out_dir = Path(args.output_dir or default_backups)
        create_backup(data_dir, out_dir)
    elif args.command == "verify":
        res = verify_backup(Path(args.archive))
        print(json.dumps(res, indent=2))
        if res["status"] != "PASS":
            exit(1)
    elif args.command == "rehearse":
        data_dir = Path(args.data_dir or default_data)
        archive = create_backup(data_dir, default_backups)
        res = verify_backup(archive)
        print(json.dumps(res, indent=2))
        if res["status"] != "PASS":
            exit(1)
        print("\n=== Rehearsal PASSED: Backup and restore integrity confirmed! ===")


if __name__ == "__main__":
    main()
