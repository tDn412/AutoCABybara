"""Tests for the unified CR repository (M3).

Covers: upsert/get/list, snapshot idempotency, frozen export, legacy ID mapping,
and WAL/concurrent access safety.
"""
from __future__ import annotations

import json
import tempfile
from pathlib import Path

import pytest

from app.cr.repository import CRRepository


@pytest.fixture
def repo(tmp_path: Path) -> CRRepository:
    return CRRepository(tmp_path / "test_autocab.db")


# ---------------------------------------------------------------------------
# CR records
# ---------------------------------------------------------------------------

def test_upsert_cr_creates_new_record(repo: CRRepository) -> None:
    record = repo.upsert_cr(
        "CR_TEST_001", "LOCAL_FOLDER", "CR_TEST_001",
        title="Test CR", status="Chưa xác minh", creator="test.user"
    )
    assert record["cr_id"] == "CR_TEST_001"
    assert record["title"] == "Test CR"
    assert record["creator"] == "test.user"


def test_upsert_cr_updates_existing_record(repo: CRRepository) -> None:
    repo.upsert_cr("CR_TEST_002", "LOCAL_FOLDER", "CR_TEST_002", title="Old title")
    updated = repo.upsert_cr("CR_TEST_002", "LOCAL_FOLDER", "CR_TEST_002", title="New title")
    assert updated["title"] == "New title"


def test_get_cr_returns_none_for_missing(repo: CRRepository) -> None:
    assert repo.get_cr("CR_NONEXISTENT") is None


def test_list_crs_returns_all_records(repo: CRRepository) -> None:
    repo.upsert_cr("CR_A", "SYS_A", "CR_A", title="A")
    repo.upsert_cr("CR_B", "SYS_B", "CR_B", title="B")
    records = repo.list_crs()
    ids = {r["cr_id"] for r in records}
    assert {"CR_A", "CR_B"}.issubset(ids)


def test_list_crs_filters_by_source_system(repo: CRRepository) -> None:
    repo.upsert_cr("CR_SYS1", "SYS_1", "CR_SYS1", title="Sys1")
    repo.upsert_cr("CR_SYS2", "SYS_2", "CR_SYS2", title="Sys2")
    records = repo.list_crs(source_system="SYS_1")
    assert all(r["source_system"] == "SYS_1" for r in records)
    assert len(records) == 1


def test_mark_sync_error(repo: CRRepository) -> None:
    repo.upsert_cr("CR_ERR", "LOCAL_FOLDER", "CR_ERR", title="Error CR")
    repo.mark_sync_error("CR_ERR", "File not found")
    record = repo.get_cr("CR_ERR")
    assert record["sync_error"] == "File not found"


# ---------------------------------------------------------------------------
# Snapshots
# ---------------------------------------------------------------------------

def test_put_snapshot_creates_new(repo: CRRepository) -> None:
    repo.upsert_cr("CR_SNAP", "LOCAL_FOLDER", "CR_SNAP", title="Snap CR")
    payload = {"scripts": [{"artifact_uid": "art-001", "steps": [{"uid": "step-001", "phase": "change"}]}]}
    result, was_existing = repo.put_snapshot(
        "snapshot-aabbccddeeff001122334455", "CR_SNAP",
        "rev-001", "parse-001", payload, "2026-09-30T00:00:00+00:00"
    )
    assert was_existing is False
    assert result["snapshot_id"] == "snapshot-aabbccddeeff001122334455"


def test_put_snapshot_is_idempotent(repo: CRRepository) -> None:
    repo.upsert_cr("CR_SNAP2", "LOCAL_FOLDER", "CR_SNAP2", title="Snap CR 2")
    payload = {"scripts": [{"artifact_uid": "art-002", "steps": []}]}
    repo.put_snapshot("snapshot-aabbccddeeff001122334456", "CR_SNAP2",
                      "rev-001", "parse-001", payload, "2026-09-30T00:00:00+00:00")
    _, was_existing = repo.put_snapshot("snapshot-aabbccddeeff001122334456", "CR_SNAP2",
                                         "rev-001", "parse-001", payload, "2026-09-30T01:00:00+00:00")
    assert was_existing is True


def test_get_snapshot_returns_none_for_missing(repo: CRRepository) -> None:
    assert repo.get_snapshot("snapshot-aabbccddeeff001122334499") is None


def test_get_latest_snapshot(repo: CRRepository) -> None:
    repo.upsert_cr("CR_SNAP3", "LOCAL_FOLDER", "CR_SNAP3", title="Snap CR 3")
    payload = {"scripts": [{"artifact_uid": "art-003", "steps": []}]}
    repo.put_snapshot("snapshot-aabbccddeeff001122334457", "CR_SNAP3",
                      "rev-001", "parse-001", payload, "2026-09-29T00:00:00+00:00")
    repo.put_snapshot("snapshot-aabbccddeeff001122334458", "CR_SNAP3",
                      "rev-002", "parse-002", payload, "2026-09-30T00:00:00+00:00")
    latest = repo.get_latest_snapshot("CR_SNAP3")
    assert latest is not None
    assert latest["snapshot_id"] == "snapshot-aabbccddeeff001122334458"


# ---------------------------------------------------------------------------
# Frozen exports
# ---------------------------------------------------------------------------

def test_frozen_export_roundtrip(repo: CRRepository) -> None:
    repo.upsert_cr("CR_EXP", "LOCAL_FOLDER", "CR_EXP", title="Export CR")
    repo.upsert_cr("CR_EXP", "LOCAL_FOLDER", "CR_EXP")  # idempotent
    payload = json.dumps({"export_id": "exp-001", "review_revision": 3}, ensure_ascii=False)
    repo.put_frozen_export("exp-001", "CR_EXP", "snapshot-aabbccddeeff001122334400", 3, payload)
    result = repo.get_frozen_export("exp-001", "CR_EXP")
    assert result is not None
    assert result["export_id"] == "exp-001"
    assert result["review_revision"] == 3


def test_frozen_export_wrong_cr_returns_none(repo: CRRepository) -> None:
    repo.upsert_cr("CR_EXP2", "LOCAL_FOLDER", "CR_EXP2", title="Export CR 2")
    payload = json.dumps({"export_id": "exp-002"}, ensure_ascii=False)
    repo.put_frozen_export("exp-002", "CR_EXP2", "snapshot-aabbccddeeff001122334401", 1, payload)
    result = repo.get_frozen_export("exp-002", "CR_WRONG")
    assert result is None


# ---------------------------------------------------------------------------
# Legacy ID mapping
# ---------------------------------------------------------------------------

def test_legacy_id_mapping(repo: CRRepository) -> None:
    repo.upsert_cr("CR_LEGACY", "GNOC", "CR_LEGACY", title="Legacy CR")
    repo.map_legacy_id("OLD_SYSTEM", "OLD-123", "CR_LEGACY")
    resolved = repo.resolve_legacy_id("OLD_SYSTEM", "OLD-123")
    assert resolved == "CR_LEGACY"


def test_legacy_id_missing_returns_none(repo: CRRepository) -> None:
    assert repo.resolve_legacy_id("OLD_SYSTEM", "NONEXISTENT") is None


def test_legacy_id_is_idempotent(repo: CRRepository) -> None:
    """Mapping the same legacy ID twice should not raise."""
    repo.upsert_cr("CR_LEG2", "GNOC", "CR_LEG2", title="Legacy 2")
    repo.map_legacy_id("SYS_X", "ID-001", "CR_LEG2")
    repo.map_legacy_id("SYS_X", "ID-001", "CR_LEG2")  # should be idempotent
    assert repo.resolve_legacy_id("SYS_X", "ID-001") == "CR_LEG2"


def test_legacy_decision_text_is_readable_in_overview(repo: CRRepository) -> None:
    repo.upsert_cr('CR_OLD', 'CAB_STUDIO_LEGACY', 'CR_OLD')
    repo.put_snapshot('old-snapshot', 'CR_OLD', 'old-revision', 'old-parse', {}, '2026-09-30')
    repo.append_review_event('old-snapshot', 'CR_OLD', 1, 'DECISION',
                             reason='Legacy mock review', value='NEEDS_UPDATE')
    decisions = repo.list_decisions('CR_OLD')
    assert decisions[0]['decision'] == 'NEEDS_UPDATE'
    assert decisions[0]['source_revision'] is None
    _, _, _, reviews = repo.overview_data()
    assert reviews['CR_OLD']['note'] == 'Legacy mock review'
