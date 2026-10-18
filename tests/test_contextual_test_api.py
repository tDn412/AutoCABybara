"""Exercise the evaluation API and both registered app entrypoints."""
import asyncio
from datetime import datetime, timezone
from types import SimpleNamespace

from fastapi import FastAPI
from fastapi.testclient import TestClient
import httpx

from app.advisor.models import BOSnapshot
from app.advisor.store import AdvisorStore
from app.advisor.test_evaluation import EvaluationInput, EvaluationResult
from app.advisor.test_evaluation_store import EvaluationStore
from app.api.test_evaluations import router
from app.api.cab_compat import get_cr_detail, router as cab_compat_router
from app.main import app as main_app
from app.advisor_main import app as advisor_app
from tests.test_advisor_api import snapshot


def fixture_app(tmp_path):
    app = FastAPI()
    app.include_router(router)
    app.state.advisor_store = AdvisorStore(tmp_path / "advisor.db")
    app.state.test_evaluation_store = EvaluationStore(tmp_path / "eval.db")
    payload = snapshot()
    payload["parsed"]["tests"] = [{"purpose": "CHECKLIST", "records": [{
        "purpose_type": "CHECKLIST", "uid": "test-1", "source": "Sheet1!5",
        "source_refs": {"expected": "Sheet1!F5"},
        "node": "PE-01", "action": "Kiểm tra BGP", "command": "show bgp summary",
        "expected": "Tất cả peer Established",
    }]}]
    app.state.advisor_store.put_snapshot(BOSnapshot.model_validate(payload), "hash-test")
    return app, payload


def body(payload):
    return {"snapshot_id": payload["snapshot_id"],
            "expected_source_revision": payload["source_revision"],
            "step_uid": "test-1",
            "captures": [{"capture_id": "after", "source_ref": "run:after",
                          "kind": "SSH_OUTPUT", "text": "Peer 192.0.2.1 Idle",
                          "node": "PE-01", "command": "show bgp summary",
                          "captured_at": datetime.now(timezone.utc).isoformat(),
                          "exit_code": 0}]}


def post(app, data, *, authorized=True):
    async def request():
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            return await client.post("/api/v1/test-evaluations", json=data,
                                     headers={"Authorization": "Bearer test-token"} if authorized else {})
    return asyncio.run(request())


def get(app, path, *, authorized=True, params=None):
    async def request():
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            return await client.get(path, params=params,
                                    headers={"Authorization": "Bearer test-token"} if authorized else {})
    return asyncio.run(request())


def test_draft_endpoint_uses_snapshot_expectation_and_stores_result(tmp_path, monkeypatch):
    app, payload = fixture_app(tmp_path)
    monkeypatch.setenv("AUTOCAB_ADVISOR_TOKEN", "test-token")

    def fake_evaluate(source, *, client=None):
        assert source.expected == "Tất cả peer Established"
        return EvaluationResult(status="COMPLETE", verdict="FAIL", reason="Peer is Idle.",
                                evidence=[{"capture_id": "after", "quote": "Idle"}],
                                step_uid=source.step_uid, expected_source=source.expected_source)

    monkeypatch.setattr("app.advisor.test_evaluation_service.evaluate_test", fake_evaluate)
    response = post(app, body(payload))
    assert response.status_code == 201
    saved = response.json()
    assert saved["result"]["verdict"] == "FAIL"
    assert saved["expected_source"] == "Sheet1!F5"
    assert app.state.test_evaluation_store.get(saved["evaluation_id"]) is not None
    assert get(app, f"/api/v1/test-evaluations/{saved['evaluation_id']}").json() == saved
    history = get(app, "/api/v1/test-evaluations", params={
        "cr_id": payload["source_cr_id"], "step_uid": "test-1",
        "source_revision": payload["source_revision"],
    })
    assert history.status_code == 200
    assert history.json() == [saved]
    assert get(app, "/api/v1/test-evaluations", params={
        "cr_id": payload["source_cr_id"], "step_uid": "test-1",
        "source_revision": "old-revision",
    }).json() == []


def test_draft_endpoint_rejects_unauthorized_stale_and_unmatched(tmp_path, monkeypatch):
    app, payload = fixture_app(tmp_path)
    monkeypatch.setenv("AUTOCAB_ADVISOR_TOKEN", "test-token")
    request = body(payload)
    assert post(app, request, authorized=False).status_code == 401
    assert post(app, {**request, "expected_source_revision": "stale"}).status_code == 409
    assert post(app, {**request, "step_uid": "other"}).status_code == 404
    bad_command = body(payload)
    bad_command["captures"][0]["command"] = "show version"
    assert post(app, bad_command).status_code == 422
    bad_target = body(payload)
    bad_target["captures"][0]["node"] = "PE-02"
    assert post(app, bad_target).status_code == 422
    assert get(app, "/api/v1/test-evaluations/missing").status_code == 404
    assert get(app, "/api/v1/test-evaluations/missing", authorized=False).status_code == 401


def test_both_entrypoints_register_endpoint_and_local_store(tmp_path, monkeypatch):
    monkeypatch.setenv("AUTOCAB_GRAPH_ENABLED", "false")
    monkeypatch.setenv("AUTOCAB_CR_DB", str(tmp_path / "cr.db"))
    monkeypatch.setenv("AUTOCAB_ADVISOR_DB", str(tmp_path / "advisor.db"))
    monkeypatch.setenv("AUTOCAB_TEST_EVALUATIONS_DB", str(tmp_path / "test_eval.db"))
    monkeypatch.setenv("AUTOCAB_ARTIFACT_DIR", str(tmp_path / "artifacts"))
    for app in (main_app, advisor_app):
        assert "/api/v1/test-evaluations" in app.openapi()["paths"]
        with TestClient(app):
            assert app.state.test_evaluation_store.path == tmp_path / "test_eval.db"


def test_cab_detail_shows_only_current_revision_assessment(tmp_path, monkeypatch):
    store = EvaluationStore(tmp_path / "eval.db")
    for revision in ("old", "revision-1"):
        source = EvaluationInput(cr_id="CR_TEST_001", source_revision=revision,
                                 step_uid="test-1", expected_source="Sheet1!F5",
                                 expected="Peer Established")
        result = EvaluationResult(status="COMPLETE", verdict="FAIL",
                                  reason="Peer is Idle.", step_uid="test-1",
                                  expected_source="Sheet1!F5",
                                  evidence=[{"capture_id": "after", "quote": "Idle"}])
        saved = store.save(source, result)
        if revision == "revision-1":
            store.append_review(saved.evaluation_id, cr_id="CR_TEST_001",
                                source_revision=revision, decision="REJECT",
                                actor="Engineer", reason="Output needs manual cross-check")
    monkeypatch.setattr("app.api.cab_common._check_origin", lambda _: None)
    monkeypatch.setattr("app.api.cab_common._detail",
                        lambda *_: {"snapshot": {"source_revision": "revision-1"}})
    request = SimpleNamespace(app=SimpleNamespace(state=SimpleNamespace(test_evaluation_store=store)))
    detail = get_cr_detail("CR_TEST_001", request)
    assert set(detail["test_evaluations"]) == {"test-1"}
    assert detail["test_evaluations"]["test-1"]["source_revision"] == "revision-1"
    assert detail["test_evaluation_reviews"][saved.evaluation_id][0]["decision"] == "REJECT"


def test_cab_review_endpoint_requires_current_snapshot(tmp_path, monkeypatch):
    app = FastAPI()
    app.include_router(cab_compat_router)
    store = EvaluationStore(tmp_path / "eval.db")
    app.state.test_evaluation_store = store
    source = EvaluationInput(cr_id="CR-1", source_revision="v1", step_uid="test-1",
                             expected_source="Sheet1!F5", expected="Peer Established")
    result = EvaluationResult(status="COMPLETE", verdict="FAIL", reason="Peer is Idle.",
                              step_uid="test-1", expected_source="Sheet1!F5")
    saved = store.save(source, result)
    monkeypatch.setattr("app.api.cab_common._check_origin", lambda _: None)
    monkeypatch.setattr("app.api.cab_common._detail",
                        lambda *_: {"snapshot": {"snapshot_id": "snapshot-1", "source_revision": "v1"}})

    async def request(body):
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            return await client.post("/api/crs/CR-1/test-evaluation-reviews", json=body)

    body = {"snapshot_id": "snapshot-1", "expected_source_revision": "v1",
            "evaluation_id": saved.evaluation_id, "decision": "REJECT", "actor": "Engineer",
            "reason": "Capture is incomplete"}
    response = asyncio.run(request(body))
    assert response.status_code == 201
    assert response.json()["decision"] == "REJECT"
    assert asyncio.run(request({**body, "expected_source_revision": "old"})).status_code == 409
    assert asyncio.run(request({**body, "evaluation_id": "missing"})).status_code == 404


def test_main_app_assessment_reaches_cab_review_without_changing_cab_decision(tmp_path, monkeypatch):
    monkeypatch.setenv("AUTOCAB_GRAPH_ENABLED", "false")
    monkeypatch.setenv("AUTOCAB_ADVISOR_TOKEN", "test-token")
    monkeypatch.setenv("AUTOCAB_CR_DB", str(tmp_path / "cr.db"))
    monkeypatch.setenv("AUTOCAB_ADVISOR_DB", str(tmp_path / "advisor.db"))
    monkeypatch.setenv("AUTOCAB_TEST_EVALUATIONS_DB", str(tmp_path / "test_eval.db"))
    monkeypatch.setenv("AUTOCAB_ARTIFACT_DIR", str(tmp_path / "artifacts"))
    monkeypatch.setattr("app.api.cab_common._check_origin", lambda _: None)
    snap = snapshot()
    snap["parsed"]["tests"] = [{"purpose": "CHECKLIST", "records": [{
        "purpose_type": "CHECKLIST", "uid": "test-1", "source": "Sheet1!5",
        "source_refs": {"expected": "Sheet1!F5"}, "node": "PE-01",
        "action": "Kiểm tra BGP", "command": "show bgp summary",
        "expected": "Tất cả peer Established",
    }]}]
    monkeypatch.setattr("app.api.cab_common._detail", lambda *_: {
        "mop": {}, "mops": [], "latest": None, "history": [], "reviews": [],
        "guides": [], "gnoc": None, "attachments": [], "gnoc_documents": [], "autocab": {},
        "snapshot": snap, "cr": {"id": "CR_TEST_001"}, "tests": snap["parsed"]["tests"],
    })

    def fake_evaluate(source, *, client=None):
        return EvaluationResult(status="COMPLETE", verdict="FAIL", reason="Peer is Idle.",
                                evidence=[{"capture_id": "after", "quote": "Idle"}],
                                step_uid=source.step_uid, expected_source=source.expected_source)

    monkeypatch.setattr("app.advisor.test_evaluation_service.evaluate_test", fake_evaluate)
    with TestClient(main_app) as client:
        headers = {"Authorization": "Bearer test-token"}
        assert client.post("/api/v1/bo-snapshots", json=snap, headers=headers).status_code == 201
        created = client.post("/api/v1/test-evaluations", json=body(snap), headers=headers)
        assert created.status_code == 201
        evaluation_id = created.json()["evaluation_id"]
        detail = client.get("/api/crs/CR_TEST_001").json()
        assert detail["test_evaluations"]["test-1"]["result"]["verdict"] == "FAIL"
        assert "cab_evaluation" not in detail["test_evaluations"]["test-1"]
        reviewed = client.post("/api/crs/CR_TEST_001/test-evaluation-reviews", json={
            "snapshot_id": snap["snapshot_id"], "expected_source_revision": snap["source_revision"],
            "evaluation_id": evaluation_id, "decision": "REJECT", "actor": "Engineer",
            "reason": "Need full peer list",
        })
        assert reviewed.status_code == 201
        detail = client.get("/api/crs/CR_TEST_001").json()
        assert detail["test_evaluation_reviews"][evaluation_id][0]["decision"] == "REJECT"
