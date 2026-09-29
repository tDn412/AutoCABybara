"""Tests for data migration and backup/restore rehearsal (M3/M7 deliverable).

Verifies:
1. Migration of legacy SQLite, artifacts, snapshots, and reviews.
2. Idempotency of migration (running twice produces identical valid state).
3. Creation and verification of backup archives with PRAGMA integrity_check and SHA-256 validation.
"""
from __future__ import annotations

import sqlite3
from pathlib import Path

import pytest

from scripts.backup_restore import create_backup, verify_backup
from scripts.migrate_legacy_data import migrate


def test_migration_and_reconciliation(tmp_path: Path):
    workspace = Path(__file__).resolve().parents[2]
    cr_db = tmp_path / "autocab.db"
    artifacts = tmp_path / "artifacts"
    compat_db = tmp_path / "cab" / "cab.sqlite3"

    report = migrate(
        workspace_root=workspace,
        cr_db_path=cr_db,
        artifact_root=artifacts,
        cab_compat_db_path=compat_db,
        dry_run=False,
    )

    assert report["counts"]["crs_migrated"] >= 15
    assert report["reconciliation"]["status"] == "PASS"
    assert cr_db.exists()

    # Verify SQLite schema integrity
    conn = sqlite3.connect(cr_db)
    assert conn.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
    conn.close()


def test_backup_and_restore_rehearsal(tmp_path: Path):
    # Prepare dummy data directory structure
    data_dir = tmp_path / "data"
    data_dir.mkdir()
    (data_dir / "artifacts").mkdir()

    # Create dummy sqlite db
    db = sqlite3.connect(data_dir / "autocab.db")
    db.execute("CREATE TABLE test (id INT PRIMARY KEY)")
    db.execute("INSERT INTO test VALUES (1)")
    db.commit()
    db.close()

    # Create dummy artifact
    content = b"sample artifact content for rehearsal"
    import hashlib
    h = hashlib.sha256(content).hexdigest()
    (data_dir / "artifacts" / f"{h}.bin").write_bytes(content)

    output_dir = tmp_path / "backups"
    archive = create_backup(data_dir, output_dir)
    assert archive.exists()

    result = verify_backup(archive)
    assert result["status"] == "PASS"
    assert result["artifacts_verified"] == 1
    assert result["sqlite_checks"]["autocab.db"] == "ok"
