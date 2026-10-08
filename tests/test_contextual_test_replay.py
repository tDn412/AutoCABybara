import hashlib
from datetime import datetime, timezone

import openpyxl
import pytest

from app.advisor.test_evaluation import EvidenceCapture, EvaluationResult
from app.advisor.test_evaluation_store import EvaluationStore
from app.advisor.test_replay import ReplayManifest, prepare_replay, run_replay


def fixture_workbook(tmp_path):
    path = tmp_path / "Checklist.xlsx"
    book = openpyxl.Workbook()
    sheet = book.active
    sheet.append(["Node mạng", "Mô tả hành động", "Lệnh thực hiện", "Kết quả mong muốn", "Kết quả"])
    sheet.append(["PE-01", "Kiểm tra phiên BGP", "show bgp summary", "Peer Established", None])
    sheet.append(["PE-01", "Kiểm tra sau", "Lệnh thực hiện", "Kết quả mong muốn", None])
    book.save(path)
    return path, hashlib.sha256(path.read_bytes()).hexdigest()


def manifest(digest, source="Sheet!2", *, node="PE-01", command="show bgp summary"):
    return ReplayManifest.model_validate({
        "source_sha256": digest,
        "rows": [{"source": source, "captures": [{
            "capture_id": "after", "source_ref": "local-run:1", "kind": "SSH_OUTPUT",
            "text": "Peer 192.0.2.1 Established", "node": node, "command": command,
            "captured_at": datetime.now(timezone.utc).isoformat(), "exit_code": 0,
        }]}],
    })


def test_replay_validates_workbook_revision_and_cell_source(tmp_path):
    path, digest = fixture_workbook(tmp_path)
    selected = prepare_replay(path, manifest(digest), cr_id="CR-1")
    assert selected[0][0]["expected_source"] == "Sheet!D2"
    with pytest.raises(ValueError, match="SHA-256"):
        prepare_replay(path, manifest("0" * 64), cr_id="CR-1")
    with pytest.raises(ValueError, match="not found"):
        prepare_replay(path, manifest(digest, "Sheet!99"), cr_id="CR-1")


@pytest.mark.parametrize("row,node,command,match", [
    ("Sheet!3", "PE-01", "show bgp summary", "no concrete"),
    ("Sheet!2", "PE-02", "show bgp summary", "target mismatch"),
    ("Sheet!2", "PE-01", "show version", "command mismatch"),
])
def test_replay_rejects_placeholder_and_wrong_capture(tmp_path, row, node, command, match):
    path, digest = fixture_workbook(tmp_path)
    with pytest.raises(ValueError, match=match):
        prepare_replay(path, manifest(digest, row, node=node, command=command), cr_id="CR-1")


def test_replay_stores_result_under_workbook_hash(tmp_path, monkeypatch):
    path, digest = fixture_workbook(tmp_path)
    store = EvaluationStore(tmp_path / "eval.db")

    def fake_evaluate(source, *, client=None):
        return EvaluationResult(status="COMPLETE", verdict="PASS",
                                reason="Peer is Established.", step_uid=source.step_uid,
                                expected_source=source.expected_source,
                                evidence=[{"capture_id": "after", "quote": "Established"}])

    monkeypatch.setattr("app.advisor.test_evaluation_service.evaluate_test", fake_evaluate)
    saved = run_replay(path, manifest(digest), cr_id="CR-1", store=store)
    assert len(saved) == 1
    assert saved[0].source_revision == digest
    assert saved[0].result.verdict == "PASS"
    assert store.for_step("CR-1", saved[0].step_uid, digest) == saved
