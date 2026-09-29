import pytest
from datetime import datetime, timezone
from fastapi.testclient import TestClient

from app.main import app
from app.mop.ocs_models import (
    CABConclusion,
    OCSScenarioType,
    TimeWindowModel,
    RatingConfigChecklist,
    TrafficMigrationChecklist,
    QualityEvidenceChecklist,
    ServiceCoverageStatus,
    OCSCabChecklistRequest,
)
from app.mop.ocs_evaluator import OCSCabEvaluator


client = TestClient(app)


def test_ocs_evaluator_th1_pass():
    presets = OCSCabEvaluator.get_presets()
    req = presets["th1_pass"]

    res = OCSCabEvaluator.evaluate(req)
    assert res.conclusion == CABConclusion.APPROVED
    assert res.can_execute is True
    assert res.delta_rollback_minutes >= 10
    assert "ĐẠT" in res.conclusion_label
    assert any("Tiến trình thời gian" in f.item for f in res.audit_findings)


def test_ocs_evaluator_th1_violation():
    presets = OCSCabEvaluator.get_presets()
    req = presets["th1_violation"]

    res = OCSCabEvaluator.evaluate(req)
    assert res.conclusion == CABConclusion.REJECTED
    assert res.can_execute is False
    assert "TỪ CHỐI" in res.conclusion_label
    
    # Check that violations are captured
    failed_items = [f.item for f in res.audit_findings if f.status == "FAIL"]
    assert any("Rollback" in item for item in failed_items)
    assert any("Ảnh hưởng chéo" in item for item in failed_items)
    assert any("Sizing" in item for item in failed_items)


def test_ocs_evaluator_th2_migration_requires_lead():
    presets = OCSCabEvaluator.get_presets()
    req = presets["th2_migration"]

    res = OCSCabEvaluator.evaluate(req)
    assert res.conclusion == CABConclusion.REQUIRES_ROOM_LEAD_APPROVAL
    assert res.can_execute is False
    assert "LÃNH ĐẠO PHÒNG" in res.conclusion_label


def test_ocs_temporal_out_of_order():
    req = OCSCabEvaluator.get_presets()["th1_pass"].model_copy(deep=True)
    # T1 after T2
    req.time_window.t1_execution_start = datetime(2026, 9, 10, 2, 30, tzinfo=timezone.utc)
    req.time_window.t2_post_check_done = datetime(2026, 9, 10, 1, 30, tzinfo=timezone.utc)

    res = OCSCabEvaluator.evaluate(req)
    assert res.conclusion == CABConclusion.REJECTED
    failed_items = [f.item for f in res.audit_findings if f.status == "FAIL"]
    assert "Tiến trình thời gian (T0-T3)" in failed_items


def test_ocs_sizing_unproven_fails():
    req = OCSCabEvaluator.get_presets()["th1_pass"].model_copy(deep=True)
    req.quality_checklist.sizing_capacity_affected = True
    req.quality_checklist.sizing_proven_by_test = False  # violation!

    res = OCSCabEvaluator.evaluate(req)
    assert res.conclusion == CABConclusion.REJECTED
    failed_items = [f.item for f in res.audit_findings if f.status == "FAIL"]
    assert "Chứng minh Sizing & Capacity (Trang 8)" in failed_items


def test_ocs_api_presets_and_evaluate():
    # 1. Test GET /api/cab/ocs/presets
    get_res = client.get("/api/cab/ocs/presets")
    assert get_res.status_code == 200
    presets_data = get_res.json()
    assert "th1_pass" in presets_data
    assert "th1_violation" in presets_data
    assert "th2_migration" in presets_data

    # 2. Test POST /api/cab/ocs/evaluate with th1_pass payload
    payload = presets_data["th1_pass"]
    post_res = client.post("/api/cab/ocs/evaluate", json=payload)
    assert post_res.status_code == 200
    eval_data = post_res.json()
    assert eval_data["conclusion"] == "APPROVED"
    assert eval_data["can_execute"] is True
    assert len(eval_data["audit_findings"]) > 0
    assert "TRÍCH YẾU BIÊN BẢN HỌP" in eval_data["cab_minutes_text"]
