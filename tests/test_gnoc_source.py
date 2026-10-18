"""CR metadata comes from the GNOC record (demo file until the API connector exists)."""
import json
import shutil
from pathlib import Path

import pytest

from app.compat import bo_bundles, gnoc_source

CASE = Path(__file__).resolve().parents[1] / "data" / "benchmarks" / "cases" / "CR_BM_BASE"
RECORD = {
    "cr_number": "CR_BM_BASE", "title": "[Manual] CR demo từ GNOC", "status": "Chờ CAB thẩm định",
    "scope": "IP", "cr_type": "Normal", "creator": "demo.user", "unit": "BO IP",
    "start_at": "20/10/2026 00:00:00", "end_at": "20/10/2026 03:00:00", "province": "Thành phố Hà Nội",
    "nodes": [{"name": "NODE-NOT-IN-MOP", "ip": "192.0.2.10"}], "workorders": [],
}


@pytest.fixture
def folder(tmp_path, monkeypatch):
    if not CASE.is_dir():
        pytest.skip("benchmark CR folder missing")
    target = tmp_path / "CR_BM_BASE"
    shutil.copytree(CASE, target)
    mock = tmp_path / "gnoc_api_mock.json"
    mock.write_text(json.dumps({"CR_BM_BASE": RECORD}, ensure_ascii=False), encoding="utf-8")
    monkeypatch.setattr(gnoc_source, "MOCK_FILE", mock)
    monkeypatch.delenv("AUTOCAB_GNOC_SOURCE", raising=False)
    return target


def test_gnoc_record_is_the_cr_metadata(folder):
    (folder / bo_bundles.CR_META_FILE).write_text(json.dumps({"title": "BO nhập tay"}), encoding="utf-8")
    meta = bo_bundles.load_bundle(folder)["metadata"]
    assert meta["provenance"] == "GNOC_API"
    assert meta["title"] == RECORD["title"]
    assert meta["status"] == "Chờ CAB thẩm định"
    assert meta["notes"] == [] and meta["mock"] is True


def test_gnoc_node_missing_from_mop_is_reported(folder):
    bundle = bo_bundles.load_bundle(folder)
    codes = [f["code"] for f in bo_bundles.bundle_findings(bundle)]
    assert "GNOC_NODE_NOT_IN_MOP" in codes
    assert "SOURCE_LIMITATION" not in codes


def test_unknown_cr_and_disabled_source_fall_back(folder, monkeypatch):
    assert gnoc_source.fetch_cr("CR_NOT_ON_GNOC") is None
    monkeypatch.setenv("AUTOCAB_GNOC_SOURCE", "off")
    assert bo_bundles.load_bundle(folder)["metadata"]["provenance"] == "BO_ENTERED"  # the folder ships a cr_meta.json


def test_demo_file_covers_every_workspace_cr():
    workspace = Path(__file__).resolve().parents[2] / "cab-assistant"
    if not workspace.is_dir():
        pytest.skip("cab-assistant workspace missing")
    records = json.loads(Path(bo_bundles.__file__).with_name("fixtures").joinpath("gnoc_api_mock.json").read_text(encoding="utf-8"))
    folders = {p.name for p in workspace.glob("CR_*") if p.is_dir()}
    assert folders <= set(records)
    for record in records.values():
        assert record["title"] and record["start_at"] and record["nodes"]
