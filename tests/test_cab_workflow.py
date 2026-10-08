"""Tests for the unified CAB workflow router (M4).

Verifies the in-process pipeline: snapshot → job → result without self-HTTP.
"""
from __future__ import annotations

import json
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.advisor.models import BOSnapshot
from app.advisor.service import AdvisorService
from app.advisor.store import AdvisorStore
from app.advisor.worker import AdvisorWorker
from app.api.cab_workflow import router as workflow_router
from app.cr.repository import CRRepository
from app.storage.artifact_store import ArtifactStore


SAMPLE_SNAPSHOT_PAYLOAD = {
    "schema_version": "cab-document-snapshot/1.0",
    "snapshot_id": "snapshot-aabb001122334455667788aa",
    "source_system": "TEST_SYSTEM",
    "source_cr_id": "CR_WORKFLOW_TEST",
    "source_revision": "rev-test-001",
    "parse_id": "parse-test-001",
    "captured_at": "2026-09-30T00:00:00Z",
    "cr": {"title": "Test workflow CR", "status": "Chưa xác minh"},
    "manifest": [],
    "parsed": {
        "scripts": [
            {
                "artifact_uid": "art-workflow-001",
                "filename": "test.xlsx",
                "mop_code": "TEST",
                "steps": [
                    {"uid": "step-001", "phase": "before", "action": "Check pre", "command": "show version"},
                    {"uid": "step-002", "phase": "change", "action": "Apply config", "command": "config t"},
                    {"uid": "step-003", "phase": "after", "action": "Verify", "command": "show interfaces"},
                ],
                "findings": [],
            }
        ]
    },
}


@pytest.fixture
def workflow_app(tmp_path: Path) -> TestClient:
    """Create a minimal FastAPI app with the workflow router and all required state."""
    app = FastAPI()
    app.include_router(workflow_router)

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

    yield TestClient(app)

    advisor_worker.stop()


# ---------------------------------------------------------------------------
# Snapshot submission
# ---------------------------------------------------------------------------

def test_submit_snapshot_creates_new(workflow_app: TestClient) -> None:
    response = workflow_app.post("/api/workflow/snapshots", json={"snapshot": SAMPLE_SNAPSHOT_PAYLOAD})
    assert response.status_code == 201
    data = response.json()
    assert data["snapshot_id"] == SAMPLE_SNAPSHOT_PAYLOAD["snapshot_id"]
    assert data["source_cr_id"] == "CR_WORKFLOW_TEST"


def test_submit_snapshot_is_idempotent(workflow_app: TestClient) -> None:
    workflow_app.post("/api/workflow/snapshots", json={"snapshot": SAMPLE_SNAPSHOT_PAYLOAD})
    response = workflow_app.post("/api/workflow/snapshots", json={"snapshot": SAMPLE_SNAPSHOT_PAYLOAD})
    assert response.status_code == 200  # replayed = 200


# ---------------------------------------------------------------------------
# Job enqueueing
# ---------------------------------------------------------------------------

def test_enqueue_job_after_snapshot(workflow_app: TestClient) -> None:
    # First submit snapshot
    workflow_app.post("/api/workflow/snapshots", json={"snapshot": SAMPLE_SNAPSHOT_PAYLOAD})

    # Then enqueue job
    response = workflow_app.post(
        "/api/workflow/jobs",
        json={
            "snapshot_id": SAMPLE_SNAPSHOT_PAYLOAD["snapshot_id"],
            "expected_source_revision": SAMPLE_SNAPSHOT_PAYLOAD["source_revision"],
            "stages": ["LINT", "CAB_RULES"],
        },
    )
    assert response.status_code in (200, 202)
    data = response.json()
    assert "job_id" in data
    assert data["status"] in ("QUEUED", "RUNNING", "COMPLETE")


def test_enqueue_job_missing_snapshot_returns_404(workflow_app: TestClient) -> None:
    response = workflow_app.post(
        "/api/workflow/jobs",
        json={
            "snapshot_id": "snapshot-aabb001122334455667788bb",
            "expected_source_revision": "rev-missing",
            "stages": ["LINT"],
        },
    )
    assert response.status_code == 404


def test_enqueue_job_wrong_revision_returns_409(workflow_app: TestClient) -> None:
    workflow_app.post("/api/workflow/snapshots", json={"snapshot": SAMPLE_SNAPSHOT_PAYLOAD})
    response = workflow_app.post(
        "/api/workflow/jobs",
        json={
            "snapshot_id": SAMPLE_SNAPSHOT_PAYLOAD["snapshot_id"],
            "expected_source_revision": "wrong-revision",
            "stages": ["LINT"],
        },
    )
    assert response.status_code == 409


# ---------------------------------------------------------------------------
# Get job
# ---------------------------------------------------------------------------

def test_get_job_after_enqueue(workflow_app: TestClient) -> None:
    workflow_app.post("/api/workflow/snapshots", json={"snapshot": SAMPLE_SNAPSHOT_PAYLOAD})
    enqueue_res = workflow_app.post(
        "/api/workflow/jobs",
        json={
            "snapshot_id": SAMPLE_SNAPSHOT_PAYLOAD["snapshot_id"],
            "expected_source_revision": SAMPLE_SNAPSHOT_PAYLOAD["source_revision"],
        },
    )
    job_id = enqueue_res.json()["job_id"]
    response = workflow_app.get(f"/api/workflow/jobs/{job_id}")
    assert response.status_code == 200
    assert response.json()["job_id"] == job_id


def test_get_nonexistent_job_returns_404(workflow_app: TestClient) -> None:
    response = workflow_app.get("/api/workflow/jobs/job-nonexistent-id")
    assert response.status_code == 404


# ---------------------------------------------------------------------------
# Synchronous evaluate
# ---------------------------------------------------------------------------

def test_evaluate_synchronous(workflow_app: TestClient) -> None:
    response = workflow_app.post(
        "/api/workflow/evaluate",
        json={
            "snapshot": SAMPLE_SNAPSHOT_PAYLOAD,
            "stages": ["LINT", "CAB_RULES"],
        },
    )
    assert response.status_code in (200, 201)
    data = response.json()
    assert "advisory_id" in data
    assert data["status"] in ("COMPLETE", "PARTIAL", "FAILED")
    assert len(data["stages"]) >= 2


# ---------------------------------------------------------------------------
# Workflow status
# ---------------------------------------------------------------------------

def test_workflow_status(workflow_app: TestClient) -> None:
    response = workflow_app.get("/api/workflow/status")
    assert response.status_code == 200
    data = response.json()
    assert data["advisor_worker"] == "running"
    assert "graph_topology" in data
    assert data["graph_topology"] == "unavailable"


def test_workflow_status_reports_stopped_worker(workflow_app: TestClient) -> None:
    workflow_app.app.state.advisor_worker.stop()
    response = workflow_app.get("/api/workflow/status")
    assert response.status_code == 200
    assert response.json()["advisor_worker"] == "stopped"
