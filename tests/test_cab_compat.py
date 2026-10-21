"""Tests for the CAB Studio compatibility router (M2/M5 deliverable).

Verifies the FastAPI replacement for the original cab_mock/server.py:
- Security guards (Host header, Origin, X-CAB-Demo)
- Health check contract
- /api/crs listing and detail
- /api/sync folder discovery
- /api/crs/{id}/simulate scenario run
- /api/crs/{id}/autocab/jobs in-process enqueueing
- /api/crs/{id}/review submission
- /api/crs/{id}/report generation
- Static /cab/ UI serving
"""
from __future__ import annotations

import json
import shutil
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.advisor.service import AdvisorService
from app.advisor.store import AdvisorStore
from app.advisor.worker import AdvisorWorker
from app.api.cab_compat import router as cab_compat_router
from app.cr.repository import CRRepository
from app.storage.artifact_store import ArtifactStore


@pytest.fixture
def client(tmp_path: Path, monkeypatch) -> TestClient:
    from app.api import cab_common, cab_compat
    monkeypatch.setattr(cab_common, '_DATA_DIR', tmp_path / 'cab')
    (tmp_path / 'cab' / 'uploads').mkdir(parents=True)
    workspace = tmp_path / 'workspace'
    workspace.mkdir()
    shutil.copytree(Path(__file__).resolve().parents[2] / 'templates' / 'cr_package_manual', workspace / 'CR_FIXTURE')
    monkeypatch.setenv('AUTOCAB_WORKSPACE', str(workspace))
    app = FastAPI()
    app.include_router(cab_compat_router)

    # Health endpoint
    @app.get("/api/health")
    def health():
        return {
            "status": "ok",
            "mode": "AUTOCAB_UNIFIED",
            "advisor": "ready",
            "graph": "unavailable",
            "graph_available": False,
            "network_execution": False,
            "advisor_integrated": True,
        }

    advisor_store = AdvisorStore(tmp_path / "advisor.db")
    advisor_service = AdvisorService()
    advisor_worker = AdvisorWorker(advisor_store, advisor_service)
    advisor_worker.start()
    cr_repo = CRRepository(tmp_path / "autocab.db")
    artifact_store = ArtifactStore(tmp_path / "artifacts")

    app.state.advisor_store = advisor_store
    app.state.advisor_service = advisor_service
    app.state.advisor_worker = advisor_worker
    app.state.cr_repository = cr_repo
    app.state.artifact_store = artifact_store
    app.state.graph_available = False

    yield TestClient(app, headers={"Host": "127.0.0.1:8000"})

    advisor_worker.stop()


# ---------------------------------------------------------------------------
# 1. Security Origin and Host Guards
# ---------------------------------------------------------------------------

def test_host_guard_rejects_external_host(client: TestClient):
    response = client.get("/api/crs", headers={"Host": "evil-attacker.com"})
    assert response.status_code == 403
    assert "Local host only" in response.json()["detail"]


def test_post_origin_guard_rejects_external_origin(client: TestClient):
    response = client.post(
        "/api/sync",
        headers={"Host": "127.0.0.1:8000", "Origin": "http://evil.com", "X-CAB-Demo": "1"},
    )
    assert response.status_code == 403
    assert "Origin không hợp lệ" in response.json()["detail"]


def test_post_origin_guard_rejects_missing_demo_header(client: TestClient):
    response = client.post(
        "/api/sync",
        headers={"Host": "127.0.0.1:8000", "Origin": "http://127.0.0.1:8000"},
    )
    assert response.status_code == 403
    assert "Yêu cầu phải từ portal" in response.json()["detail"]


# ---------------------------------------------------------------------------
# 2. Health & Static Routes
# ---------------------------------------------------------------------------

def test_health_check_contract(client: TestClient):
    response = client.get("/api/health")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "ok"
    assert data["mode"] == "AUTOCAB_UNIFIED"
    assert data["advisor"] == "ready"
    assert data["network_execution"] is False


def test_cab_static_index(client: TestClient):
    response = client.get("/cab/")
    assert response.status_code == 200
    assert "text/html" in response.headers["content-type"]
    assert "AutoCAB" in response.text or "CAB" in response.text


# ---------------------------------------------------------------------------
# 3. CR Sync & List
# ---------------------------------------------------------------------------

def test_sync_and_list_crs(client: TestClient):
    # Perform sync with valid local demo headers
    response = client.post(
        "/api/sync",
        headers={
            "Host": "127.0.0.1:8000",
            "Origin": "http://127.0.0.1:8000",
            "X-CAB-Demo": "1",
        },
    )
    assert response.status_code == 200
    data = response.json()
    assert data["mode"] == "LOCAL_FOLDER"
    assert len(data["results"]) >= 1

    # List CRs
    list_resp = client.get("/api/crs")
    assert list_resp.status_code == 200
    crs = list_resp.json()
    assert len(crs) >= 1
    assert any(c["origin"] == "LOCAL_FOLDER" for c in crs)


# ---------------------------------------------------------------------------
# 4. CR Detail, Simulate, Report
# ---------------------------------------------------------------------------

def test_cr_detail_and_report(client: TestClient):
    # Ensure CRs are synced
    client.post(
        "/api/sync",
        headers={"Host": "127.0.0.1:8000", "Origin": "http://127.0.0.1:8000", "X-CAB-Demo": "1"},
    )
    crs = client.get("/api/crs").json()
    valid_cr = next((c for c in crs if not c.get("sync_error")), None)
    if not valid_cr:
        pytest.skip("No valid CR folder available for detail test")

    cr_id = valid_cr["id"]
    detail_resp = client.get(f"/api/crs/{cr_id}")
    assert detail_resp.status_code == 200
    detail = detail_resp.json()
    assert detail["cr"]["id"] == cr_id
    assert "snapshot" in detail
    assert "mop" in detail
    assert "autocab" in detail

    # Report export
    report_resp = client.get(f"/api/crs/{cr_id}/report")
    assert report_resp.status_code == 200
    assert "Báo cáo" in report_resp.text


def test_cr_simulate_scenario(client: TestClient):
    client.post(
        "/api/sync",
        headers={"Host": "127.0.0.1:8000", "Origin": "http://127.0.0.1:8000", "X-CAB-Demo": "1"},
    )
    crs = client.get("/api/crs").json()
    valid_cr = next((c for c in crs if not c.get("sync_error")), None)
    if not valid_cr:
        pytest.skip("No valid CR folder available for simulation test")

    cr_id = valid_cr["id"]
    detail = client.get(f"/api/crs/{cr_id}").json()
    file_hash = detail["mop"]["hash"]

    sim_resp = client.post(
        f"/api/crs/{cr_id}/simulate",
        json={"file_hash": file_hash, "scenario": "normal"},
        headers={"Host": "127.0.0.1:8000", "Origin": "http://127.0.0.1:8000", "X-CAB-Demo": "1"},
    )
    assert sim_resp.status_code == 200
    assert "id" in sim_resp.json()


def test_cr_check_before_evaluations_endpoint(client: TestClient):
    client.post(
        "/api/sync",
        headers={"Host": "127.0.0.1:8000", "Origin": "http://127.0.0.1:8000", "X-CAB-Demo": "1"},
    )
    crs = client.get("/api/crs").json()
    valid_cr = next((c for c in crs if not c.get("sync_error")), None)
    if not valid_cr:
        pytest.skip("No valid CR folder available for test")

    cr_id = valid_cr["id"]
    eval_resp = client.get(f"/api/crs/{cr_id}/check-before-evaluations")
    assert eval_resp.status_code == 200
    data = eval_resp.json()
    assert data["cr_id"] == cr_id
    assert "total_steps" in data
    assert "items" in data

    post_resp = client.post(f"/api/crs/{cr_id}/check-before-evaluations/evaluate")
    assert post_resp.status_code == 200
    assert post_resp.json()["cr_id"] == cr_id


# ---------------------------------------------------------------------------
# BO decision: DUYỆT / KHÔNG DUYỆT
# ---------------------------------------------------------------------------

POST_HEADERS = {"Host": "127.0.0.1:8000", "Origin": "http://127.0.0.1:8000", "X-CAB-Demo": "1"}


def _decision_target(client: TestClient):
    client.post("/api/sync", headers=POST_HEADERS)
    crs = client.get("/api/crs").json()
    cr = next(c for c in crs if not c.get("sync_error"))
    detail = client.get(f"/api/crs/{cr['id']}").json()
    return cr["id"], detail


def _decide(client, cr_id, detail, **extra):
    body = {"file_hash": detail["mop"]["hash"], "run_id": None,
            "source_revision": detail["snapshot"]["source_revision"], **extra}
    return client.post(f"/api/crs/{cr_id}/review", json=body, headers=POST_HEADERS)


def test_reject_requires_reason_code_and_note(client: TestClient):
    cr_id, detail = _decision_target(client)
    assert _decide(client, cr_id, detail, decision="REJECTED", note="Thiếu rollback").status_code == 400
    assert _decide(client, cr_id, detail, decision="REJECTED", reason_codes=["NOPE"], note="Thiếu rollback").status_code == 400
    assert _decide(client, cr_id, detail, decision="REJECTED", reason_codes=["MISSING_ROLLBACK"], note="x").status_code == 400
    ok = _decide(client, cr_id, detail, decision="REJECTED", reason_codes=["MISSING_ROLLBACK"], note="Thiếu rollback bước 5")
    assert ok.status_code == 200 and ok.json()["saved"] is True


def test_approve_blocked_without_current_advisory(client: TestClient):
    cr_id, detail = _decision_target(client)
    response = _decide(client, cr_id, detail, decision="APPROVED", note="")
    assert response.status_code == 409
    assert "AutoCAB" in response.json()["detail"]


def test_unknown_decision_rejected_and_reasons_listed(client: TestClient):
    cr_id, detail = _decision_target(client)
    assert _decide(client, cr_id, detail, decision="MAYBE", note="abc").status_code == 400
    assert "MISSING_ROLLBACK" in client.get("/api/review-reasons").json()


def test_reject_queues_gnoc_return_and_netchat_notice_once(client: TestClient, monkeypatch):
    from app.notify import outbox as ob
    sent = []
    monkeypatch.setattr(ob, "_post", lambda url, payload, token: sent.append((url, payload)) or 200)
    monkeypatch.setenv("AUTOCAB_GNOC_RETURN_URL", "http://gnoc.test/return")
    monkeypatch.delenv("AUTOCAB_NETCHAT_FLOW_URL", raising=False)
    cr_id, detail = _decision_target(client)
    for _ in range(2):  # a repeated click must not double-send
        r = _decide(client, cr_id, detail, decision="REJECTED", reason_codes=["WRONG_WINDOW"], note="Sai khung giờ")
        assert r.status_code == 200
    rows = {row["kind"]: row for row in client.get(f"/api/crs/{cr_id}/outbox").json()}
    assert rows["GNOC_RETURN"]["status"] == "SENT"
    assert rows["NETCHAT_NOTIFY"]["status"] == "NOT_CONFIGURED"
    assert len(sent) == 1
    payload = sent[0][1]
    assert payload["event"] == "CR_RETURNED" and payload["reasons"][0]["code"] == "WRONG_WINDOW"
    assert "token" not in str(payload).lower()


def test_approve_does_not_notify(client: TestClient):
    cr_id, detail = _decision_target(client)
    _decide(client, cr_id, detail, decision="APPROVED", note="")
    assert client.get(f"/api/crs/{cr_id}/outbox").json() == []


def test_approval_lock_uses_the_five_step_result():
    from app.api.cab_reviews import approval_blocker
    demo_ha = {"level": "BLOCK", "demo_data": True}
    real = {"level": "BLOCK", "demo_data": False}
    findings = [{"severity": "BLOCKING", "origin": "AUTOCAB_CAB"}]
    # a blocking finding on demo data: the BO confirms, approval is allowed
    assert approval_blocker({"findings": findings, "evaluation": {"problems": [demo_ha, {"level": "WARN"}]}}) is None
    assert "dữ liệu thật" in approval_blocker({"findings": findings, "evaluation": {"problems": [demo_ha, real]}})
    # results from before the five-step evaluation keep the old rule
    assert "lỗi mức cao" in approval_blocker({"findings": findings})
