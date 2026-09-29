from __future__ import annotations

from datetime import datetime, timezone
import time

from fastapi.testclient import TestClient

from app.advisor_main import app


def snapshot() -> dict:
    return {
        "schema_version": "cab-document-snapshot/1.0",
        "snapshot_id": "snapshot-0123456789abcdef01234567",
        "source_system": "LOCAL_FOLDER",
        "source_cr_id": "CR_TEST_001",
        "source_revision": "revision-1",
        "parse_id": "parse-1",
        "captured_at": datetime.now(timezone.utc).isoformat(),
        "cr": {"id": "CR_TEST_001", "title": "Test BO snapshot"},
        "manifest": [{"artifact_uid": "artifact-a", "filename": "mop.xlsx", "sha256": "a" * 64, "role": "mop"}],
        "parsed": {
            "scripts": [{
                "artifact_uid": "artifact-a",
                "filename": "mop.xlsx",
                "mop_code": "MOP-1",
                "parser_contract": {"version": "2.1"},
                "sheets": ["Check Before Change", "Execute", "Check After Change"],
                "nodes": [{"name": "PE-01", "ip": "10.0.0.1"}],
                "tasks": [{"uid": "task-a", "name": "Change"}],
                "steps": [
                    {"uid": "step-a", "phase": "before", "source": "Check Before Change!E4", "node": "PE-01", "command": "show version", "expected": "NOT NULL", "action": "Precheck", "task_name": "Check trước"},
                    {"uid": "step-b", "phase": "change", "source": "Execute!E5", "node": "PE-01", "command": "set route <NEXT_HOP>", "expected": "NO CHECK", "action": "Change", "task_name": "Change"},
                    {"uid": "step-c", "phase": "rollback", "source": "Execute!L5", "node": "PE-01", "command": "delete route <NEXT_HOP>", "expected": "NO CHECK", "action": "Rollback", "task_name": "Change"},
                    {"uid": "step-d", "phase": "after", "source": "Check After Change!E4", "node": "PE-01", "command": "show route", "expected": "NOT NULL", "action": "Aftercheck", "task_name": "Check sau"},
                ],
                "findings": [{"id": "BO-1", "code": "BO_TEST", "severity": "LOW", "title": "BO evidence", "detail": "Review source", "source": "Execute!E5", "node": "PE-01"}],
                "ignored_rows": [], "coverage": {"parsed_steps": 4, "ignored_rows": 0},
            }],
            "guides": [], "tests": [], "gnoc": None,
        },
    }


def test_advisor_runs_without_neo4j_and_is_idempotent(tmp_path, monkeypatch):
    monkeypatch.setenv("AUTOCAB_ADVISOR_TOKEN", "test-service-token")
    monkeypatch.setenv("AUTOCAB_ADVISOR_DB", str(tmp_path / "advisor.db"))
    headers = {"Authorization": "Bearer test-service-token"}
    with TestClient(app) as client:
        created = client.post("/api/v1/bo-snapshots", json=snapshot(), headers=headers)
        assert created.status_code == 201
        replay = client.post("/api/v1/bo-snapshots", json=snapshot(), headers=headers)
        assert replay.status_code == 200

        request = {
            "snapshot_id": snapshot()["snapshot_id"],
            "expected_source_revision": "revision-1",
            "stages": ["LINT", "CAB_RULES"],
        }
        advisory_headers = {**headers, "Idempotency-Key": "CR_TEST_001:revision-1"}
        result = client.post("/api/v1/advisories", json=request, headers=advisory_headers)
        assert result.status_code == 201
        payload = result.json()
        assert payload["status"] == "PARTIAL"
        assert any(item["origin"] == "BO_RULE" for item in payload["findings"])
        assert any(item["origin"] == "AUTOCAB_LINT" for item in payload["findings"])
        assert next(item for item in payload["stages"] if item["stage"] == "CAB_RULES")["status"] == "NOT_EVALUABLE"

        replay = client.post("/api/v1/advisories", json=request, headers=advisory_headers)
        assert replay.status_code == 200
        assert replay.json()["advisory_id"] == payload["advisory_id"]


def test_advisor_rejects_missing_auth_and_stale_revision(tmp_path, monkeypatch):
    monkeypatch.setenv("AUTOCAB_ADVISOR_TOKEN", "test-service-token")
    monkeypatch.setenv("AUTOCAB_ADVISOR_DB", str(tmp_path / "advisor.db"))
    with TestClient(app) as client:
        assert client.post("/api/v1/bo-snapshots", json=snapshot()).status_code == 401
        headers = {"Authorization": "Bearer test-service-token"}
        assert client.post("/api/v1/bo-snapshots", json=snapshot(), headers=headers).status_code == 201
        response = client.post(
            "/api/v1/advisories",
            json={"snapshot_id": snapshot()["snapshot_id"], "expected_source_revision": "stale"},
            headers={**headers, "Idempotency-Key": "stale-revision-request"},
        )
        assert response.status_code == 409


def test_durable_job_is_idempotent_and_exposes_completed_result(tmp_path, monkeypatch):
    monkeypatch.setenv("AUTOCAB_ADVISOR_TOKEN", "test-service-token")
    monkeypatch.setenv("AUTOCAB_ADVISOR_DB", str(tmp_path / "advisor.db"))
    headers = {"Authorization": "Bearer test-service-token"}
    with TestClient(app) as client:
        assert client.post("/api/v1/bo-snapshots", json=snapshot(), headers=headers).status_code == 201
        request = {
            "snapshot_id": snapshot()["snapshot_id"],
            "expected_source_revision": "revision-1",
            "stages": ["LINT", "CAB_RULES"],
        }
        job_headers = {**headers, "Idempotency-Key": "durable-job-revision-1"}
        created = client.post("/api/v1/advisory-jobs", json=request, headers=job_headers)
        assert created.status_code == 202
        job = created.json()
        deadline = time.monotonic() + 3
        while job["status"] in {"QUEUED", "RUNNING"} and time.monotonic() < deadline:
            time.sleep(0.02)
            job = client.get(f"/api/v1/advisory-jobs/{job['job_id']}", headers=headers).json()
        assert job["status"] == "COMPLETE"
        assert job["advisory"]["status"] == "PARTIAL"
        replay = client.post("/api/v1/advisory-jobs", json=request, headers=job_headers)
        assert replay.status_code == 200
        assert replay.json()["job_id"] == job["job_id"]

        changed = dict(request, stages=["LINT"])
        conflict = client.post("/api/v1/advisory-jobs", json=changed, headers=job_headers)
        assert conflict.status_code == 409


def test_snapshot_rejects_duplicate_step_uid(tmp_path, monkeypatch):
    monkeypatch.setenv("AUTOCAB_ADVISOR_TOKEN", "test-service-token")
    monkeypatch.setenv("AUTOCAB_ADVISOR_DB", str(tmp_path / "advisor.db"))
    invalid = snapshot()
    invalid["parsed"]["scripts"][0]["steps"][1]["uid"] = "step-a"
    with TestClient(app) as client:
        response = client.post(
            "/api/v1/bo-snapshots", json=invalid,
            headers={"Authorization": "Bearer test-service-token"},
        )
        assert response.status_code == 422
