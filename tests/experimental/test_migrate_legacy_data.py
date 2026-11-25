"""Migration of legacy CAB Studio data (scripts/migrate_legacy_data.py); needs the old cab_mock data outside the repo."""
from __future__ import annotations

import sqlite3
from pathlib import Path

import pytest

from scripts.migrate_legacy_data import migrate


def test_migration_and_reconciliation(tmp_path: Path):
    # Legacy CAB Studio data (cab-assistant/cab_mock) lives next to the repo, not in it.
    workspace = Path(__file__).resolve().parents[3]
    if not (workspace / "cab-assistant" / "cab_mock" / "data" / "cab.sqlite3").is_file():
        pytest.skip("legacy cab_mock data not available at " + str(workspace))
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
