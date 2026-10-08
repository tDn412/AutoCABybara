import pytest
import json
from pathlib import Path
from fastapi.testclient import TestClient
from app.main import app

client = TestClient(app)


def test_standardize_bo_ip_cisco_preset():
    response = client.post("/api/cr/standardize", json={"preset_key": "PRESET_BO_IP_CISCO"})
    assert response.status_code == 200
    data = response.json()
    assert data["cr_id"] == "CR-IP-CISCO-01"
    assert "Reboot to fix high memory bug" in data["title"]
    assert len(data["stages"]) == 4
    assert data["stages"][0]["status"] == "SUCCESS"
    assert data["stages"][3]["status"] == "SUCCESS"
    assert len(data["paired_commands"]) > 0
    assert "HLC9102.ISP.N3172.GOM.02" in str(data["target_nodes"])
    assert data["rollback_time_minutes"] <= 10


def test_standardize_bo_ip_vipa_preset():
    response = client.post("/api/cr/standardize", json={"preset_key": "PRESET_BO_IP_VIPA"})
    assert response.status_code == 200
    data = response.json()
    assert data["cr_id"] == "CR-IP-VIPA-02"
    assert len(data["stages"]) == 4
    assert len(data["paired_commands"]) > 0


def test_standardize_ocs_preset_and_submit(tmp_path, monkeypatch):
    from app.api import review_queue

    source_path = Path(__file__).resolve().parents[1] / "data" / "cr.json"
    original = source_path.read_bytes()
    test_cr_path = tmp_path / "cr.json"
    test_cr_path.write_bytes(original)

    def isolated_path(value):
        if str(value) in {"/workspace/data/cr.json", "data/cr.json"}:
            return test_cr_path
        return Path(value)

    monkeypatch.setattr(review_queue, "Path", isolated_path)
    # 1. Standardize OCS 6.1 Pass
    res1 = client.post("/api/cr/standardize", json={"preset_key": "PRESET_OCS_61_PASS"})
    assert res1.status_code == 200
    cr_data = res1.json()["standardized_cr"]
    assert cr_data["id"] == "CR-001"

    # 2. Submit to queue
    res2 = client.post("/api/cr/submit", json={"cr": cr_data})
    assert res2.status_code == 200
    submit_res = res2.json()
    assert submit_res["success"] is True
    assert submit_res["cr_id"] == "CR-001"
    assert "queue_summary" in submit_res
    assert any(cr["id"] == "CR-001" for cr in json.loads(test_cr_path.read_text()))
    assert source_path.read_bytes() == original


def test_standardize_bad_mop_detects_flaws():
    response = client.post("/api/cr/standardize", json={"preset_key": "PRESET_BAD_MOP"})
    assert response.status_code == 200
    data = response.json()
    assert data["error_count"] > 0 or data["warning_count"] > 0
    assert data["is_valid"] is False
    assert any(s["status"] == "WARNING" for s in data["stages"])
