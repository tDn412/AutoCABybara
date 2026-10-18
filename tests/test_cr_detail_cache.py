"""The CR view parses Office files once per source revision and stays small in the browser."""
import json
import os
import shutil
import sqlite3
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.advisor.store import AdvisorStore
from app.api import cab_common, cab_compat
from app.compat import bo_bundles
from app.cr import detail as cr_detail
from app.cr.repository import CRRepository
from app.cr.sources import upsert_folder_cr
from app.storage.artifact_store import ArtifactStore

CASE = Path(__file__).resolve().parents[1] / "data" / "benchmarks" / "cases" / "CR_BM_BASE"
HEADERS = {"Host": "127.0.0.1:8000", "X-CAB-Demo": "1"}


@pytest.fixture
def portal(tmp_path, monkeypatch):
    if not CASE.is_dir():
        pytest.skip("benchmark CR folder missing")
    cr_detail.SOURCES.clear()
    cr_detail.BUNDLES.clear()
    folder = tmp_path / "CR_BM_BASE"
    shutil.copytree(CASE, folder)
    calls = []
    real = bo_bundles.load_bundle

    def counting(path):
        calls.append(Path(path).name)
        return real(path)

    monkeypatch.setattr(cr_detail, "load_bundle", counting)
    monkeypatch.setattr(cab_common, "_DATA_DIR", tmp_path / "cab")
    monkeypatch.setenv("LLM_API_KEY", "")
    repo = CRRepository(tmp_path / "autocab.db")
    upsert_folder_cr("CR_BM_BASE", folder, repo, ArtifactStore(tmp_path / "artifacts"))
    app = FastAPI()
    app.include_router(cab_compat.router)
    app.state.cr_repository = repo
    app.state.advisor_store = AdvisorStore(tmp_path / "advisor.db")
    with TestClient(app, headers=HEADERS) as client:
        yield client, repo, folder, calls
    cr_detail.SOURCES.clear()
    cr_detail.BUNDLES.clear()


def test_sync_and_repeated_views_parse_the_files_once(portal):
    client, _, _, calls = portal
    for _ in range(3):
        assert client.get("/api/crs/CR_BM_BASE").status_code == 200
    assert client.get("/api/crs/CR_BM_BASE/autocab/jobs").status_code == 200
    assert calls == ["CR_BM_BASE"]


def test_changed_file_is_parsed_again_and_gets_a_new_revision(portal):
    client, _, folder, calls = portal
    before = client.get("/api/crs/CR_BM_BASE").json()["snapshot"]["source_revision"]
    meta = folder / "cr_meta.json"
    meta.write_text(json.dumps({**json.loads(meta.read_text(encoding="utf-8")), "creator": "changed-by-test"}), encoding="utf-8")
    os.utime(meta, ns=(meta.stat().st_atime_ns, meta.stat().st_mtime_ns + 10_000_000))
    after = client.get("/api/crs/CR_BM_BASE").json()["snapshot"]["source_revision"]
    assert after != before
    assert calls == ["CR_BM_BASE", "CR_BM_BASE"]


def test_browser_view_omits_internal_copies_and_rebuilds_exactly(portal):
    client, repo, _, _ = portal
    full = cab_common._build_detail("CR_BM_BASE", repo, client.app.state.advisor_store)
    sent = client.get("/api/crs/CR_BM_BASE").json()
    assert "parsed" not in sent["snapshot"] and sent["snapshot"]["snapshot_id"] == full["snapshot"]["snapshot_id"]
    assert all("document" not in m for m in sent["mops"]) and "document" not in sent["mop"]
    mop = sent["mop"]
    assert mop.pop("derived_from_mops") is True
    # same reconstruction as restoreCombinedMop() in app.js
    mop["steps"] = [s for m in sent["mops"] for s in m["steps"]]
    mop["tasks"] = [t for m in sent["mops"] for t in m.get("tasks", [])]
    mop["findings"] = [f for m in sent["mops"] for f in m["findings"]] + mop.pop("extra_findings")
    assert mop == {k: v for k, v in full["mop"].items() if k != "document"}


def test_listing_never_reads_the_bundle_column(portal):
    _, repo, _, _ = portal
    rows = repo.list_crs()
    assert rows and all("bundle" not in row for row in rows)
    assert repo.get_cr("CR_BM_BASE")["bundle"] == "{}"  # folder CRs no longer store their parse


def test_snapshot_is_stored_once_and_keeps_its_first_capture_time(portal):
    client, repo, _, _ = portal
    first = client.get("/api/crs/CR_BM_BASE").json()["snapshot"]
    second = client.get("/api/crs/CR_BM_BASE").json()["snapshot"]
    assert first["captured_at"] == second["captured_at"]
    with sqlite3.connect(repo.path) as db:
        assert db.execute("SELECT COUNT(*) FROM cr_source_snapshots WHERE cr_id='CR_BM_BASE'").fetchone()[0] == 1
    forged = {**cr_detail.parsed_source(repo.get_studio_cr("CR_BM_BASE"), cab_common._locator())["snapshot"], "parse_id": "other"}
    with pytest.raises(ValueError):
        repo.save_source_snapshot(forged)


def test_migration_drops_stored_folder_parses(tmp_path):
    path = tmp_path / "old.db"
    repo = CRRepository(path)
    repo.upsert_cr("CR_A", "LOCAL_FOLDER", "CR_A", origin="LOCAL_FOLDER", bundle='{"big": 1}')
    repo.upsert_cr("CR_B", "PARSED_FIXTURE", "CR_B", origin="PARSED_FIXTURE", bundle='{"keep": 1}')
    with sqlite3.connect(path) as db:
        db.execute("DELETE FROM schema_migrations WHERE version=3")
    CRRepository(path)
    assert repo.get_cr("CR_A")["bundle"] == "{}"
    assert repo.get_cr("CR_B")["bundle"] == '{"keep": 1}'


def test_same_size_same_mtime_rewrite_is_still_detected(portal):
    client, _, folder, calls = portal
    before = client.get("/api/crs/CR_BM_BASE").json()["snapshot"]["source_revision"]
    meta = folder / "cr_meta.json"
    stat = meta.stat()
    data = json.loads(meta.read_text(encoding="utf-8"))
    data["creator"] = "X" * len(str(data.get("creator", ""))) if data.get("creator") else "X"
    text = json.dumps(data, ensure_ascii=False)
    old = meta.read_text(encoding="utf-8")
    text = text + " " * max(0, len(old.encode()) - len(text.encode()))
    meta.write_text(text, encoding="utf-8")
    os.utime(meta, ns=(stat.st_atime_ns, stat.st_mtime_ns))
    after = client.get("/api/crs/CR_BM_BASE").json()["snapshot"]["source_revision"]
    assert after != before and len(calls) == 2


def test_periodic_sync_skips_unchanged_folders_even_after_cache_eviction(portal, tmp_path):
    _, repo, folder, calls = portal
    cr_detail.BUNDLES.clear()
    artifacts = ArtifactStore(tmp_path / "artifacts")
    assert upsert_folder_cr("CR_BM_BASE", folder, repo, artifacts) == "UNCHANGED"
    assert calls == ["CR_BM_BASE"]
    meta = folder / "cr_meta.json"
    meta.write_text(json.dumps({**json.loads(meta.read_text(encoding="utf-8")), "unit": "changed"}), encoding="utf-8")
    assert upsert_folder_cr("CR_BM_BASE", folder, repo, artifacts) == "UPDATED"
    assert calls == ["CR_BM_BASE", "CR_BM_BASE"]
