"""Unified CAB workflow router — M4 deliverable.

This router exposes the merged BO + AutoCAB pipeline as a cohesive API:
  intake/upload → snapshot → advisory job → results

It replaces:
  - CAB Studio's self-HTTP calls to the Advisor via autocab_adapter.py
  - The separate advisor_main.py entry point

All calls are now in-process (no HTTP hop between services).
Graph topology features degrade gracefully when Neo4j is unavailable.
"""
from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from uuid import uuid4

from fastapi import APIRouter, Depends, Header, HTTPException, Request, Response
from pydantic import BaseModel, Field

from app.advisor.models import AdvisoryCreateRequest, AdvisoryJob, AdvisoryResult, BOSnapshot
from app.advisor.service import AdvisorService, canonical_hash
from app.advisor.store import AdvisorStore, IdempotencyConflict, QueueFull, SnapshotConflict
from app.cr.repository import CRRepository


router = APIRouter(prefix="/api/workflow", tags=["cab-workflow"])


# ---------------------------------------------------------------------------
# Dependency helpers
# ---------------------------------------------------------------------------

def _advisor_store(request: Request) -> AdvisorStore:
    return request.app.state.advisor_store


def _advisor_service(request: Request) -> AdvisorService:
    return request.app.state.advisor_service


def _cr_repository(request: Request) -> CRRepository:
    return request.app.state.cr_repository


# ---------------------------------------------------------------------------
# Models
# ---------------------------------------------------------------------------

class SnapshotSubmitRequest(BaseModel):
    """Submit a BO snapshot directly (in-process, no HTTP hop required)."""
    snapshot: BOSnapshot


class WorkflowEnqueueRequest(BaseModel):
    """Enqueue an advisory job for a previously submitted snapshot."""
    snapshot_id: str
    expected_source_revision: str
    review_revision: int = Field(default=0, ge=0)
    confirmed_fields: dict = Field(default_factory=dict)
    step_corrections: dict = Field(default_factory=dict)
    topology: dict | None = None
    confirmed_effects: dict = Field(default_factory=dict)
    stages: list[str] = Field(default_factory=lambda: ["LINT", "CAB_RULES"])


class WorkflowEvaluateRequest(BaseModel):
    """Synchronous evaluation (for small snapshots / test mode)."""
    snapshot: BOSnapshot
    confirmed_fields: dict = Field(default_factory=dict)
    step_corrections: dict = Field(default_factory=dict)
    topology: dict | None = None
    confirmed_effects: dict = Field(default_factory=dict)
    stages: list[str] = Field(default_factory=lambda: ["LINT", "CAB_RULES"])


# ---------------------------------------------------------------------------
# Snapshot endpoints (in-process, replaces advisor self-HTTP)
# ---------------------------------------------------------------------------

@router.post("/snapshots", response_model=BOSnapshot, tags=["cab-workflow"])
def submit_snapshot(
    body: SnapshotSubmitRequest,
    response: Response,
    store: AdvisorStore = Depends(_advisor_store),
    cr_repo: CRRepository = Depends(_cr_repository),
) -> BOSnapshot:
    """Submit a BO snapshot for advisory processing.

    Replaces the self-HTTP call to /api/v1/bo-snapshots in autocab_adapter.py.
    Also registers the CR in the unified CR repository.
    """
    snapshot = body.snapshot
    hash_payload = snapshot.model_dump(mode="json")
    hash_payload.pop("captured_at", None)
    payload_hash = canonical_hash(hash_payload)

    try:
        saved, replayed = store.put_snapshot(snapshot, payload_hash)
    except SnapshotConflict as error:
        raise HTTPException(status_code=409, detail=str(error)) from error

    # Also register in the unified CR repository
    try:
        cr_repo.upsert_cr(
            cr_id=snapshot.source_cr_id,
            source_system=snapshot.source_system,
            source_cr_id=snapshot.source_cr_id,
            title=snapshot.cr.get("title", ""),
            status=snapshot.cr.get("status", "Chưa xác minh"),
            creator=snapshot.cr.get("creator", ""),
            cab_user=snapshot.cr.get("cab_user", ""),
            unit=snapshot.cr.get("unit", ""),
        )
        payload_dict = snapshot.model_dump(mode="json")
        cr_repo.put_snapshot(
            snapshot_id=snapshot.snapshot_id,
            cr_id=snapshot.source_cr_id,
            source_revision=snapshot.source_revision,
            parse_id=snapshot.parse_id,
            payload=payload_dict,
            captured_at=snapshot.captured_at.isoformat(),
        )
    except Exception:
        pass  # CR registry sync failure should not block advisory workflow

    response.status_code = 200 if replayed else 201
    return saved


# ---------------------------------------------------------------------------
# Advisory job endpoints (in-process)
# ---------------------------------------------------------------------------

@router.post("/jobs", response_model=AdvisoryJob, tags=["cab-workflow"])
def enqueue_advisory_job(
    body: WorkflowEnqueueRequest,
    response: Response,
    idempotency_key: str = Header(default="", alias="Idempotency-Key"),
    store: AdvisorStore = Depends(_advisor_store),
) -> AdvisoryJob:
    """Enqueue an advisory analysis job.

    Replaces POST /api/v1/advisory-jobs. Uses in-process store directly.
    """
    snapshot = store.get_snapshot(body.snapshot_id)
    if snapshot is None:
        raise HTTPException(status_code=404, detail="BO snapshot not found")
    if snapshot.source_revision != body.expected_source_revision:
        raise HTTPException(status_code=409, detail="BO source revision changed")

    request_body = AdvisoryCreateRequest(
        snapshot_id=body.snapshot_id,
        expected_source_revision=body.expected_source_revision,
        review_revision=body.review_revision,
        confirmed_fields=body.confirmed_fields,
        step_corrections=body.step_corrections,
        topology=body.topology,
        confirmed_effects=body.confirmed_effects,
        stages=body.stages,
    )
    request_hash = canonical_hash(request_body.model_dump(mode="json"))
    # Auto-generate idempotency key if not provided
    if not idempotency_key:
        idempotency_key = hashlib.sha256(request_hash.encode()).hexdigest()

    try:
        job, replayed = store.enqueue_job(request_body, idempotency_key, request_hash)
    except IdempotencyConflict as error:
        raise HTTPException(status_code=409, detail=str(error)) from error
    except QueueFull as error:
        raise HTTPException(status_code=429, detail=str(error)) from error

    response.status_code = 200 if replayed else 202
    return job


@router.get("/jobs/{job_id}", response_model=AdvisoryJob, tags=["cab-workflow"])
def get_advisory_job(
    job_id: str,
    store: AdvisorStore = Depends(_advisor_store),
) -> AdvisoryJob:
    """Poll advisory job status."""
    job = store.get_job(job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="Advisory job not found")
    return job


# ---------------------------------------------------------------------------
# Synchronous evaluation (for small payloads, test mode, or sync callers)
# ---------------------------------------------------------------------------

@router.post("/evaluate", response_model=AdvisoryResult, tags=["cab-workflow"])
def evaluate_synchronous(
    body: WorkflowEvaluateRequest,
    response: Response,
    store: AdvisorStore = Depends(_advisor_store),
    service: AdvisorService = Depends(_advisor_service),
    cr_repo: CRRepository = Depends(_cr_repository),
) -> AdvisoryResult:
    """Evaluate synchronously (blocking).

    Replaces the synchronous evaluate() path in autocab_adapter.py.
    Only suitable for small snapshots; prefer async jobs for production.
    """
    snapshot = body.snapshot
    hash_payload = snapshot.model_dump(mode="json")
    hash_payload.pop("captured_at", None)
    payload_hash = canonical_hash(hash_payload)

    try:
        saved_snapshot, _ = store.put_snapshot(snapshot, payload_hash)
    except SnapshotConflict as error:
        raise HTTPException(status_code=409, detail=str(error)) from error

    request_body = AdvisoryCreateRequest(
        snapshot_id=saved_snapshot.snapshot_id,
        expected_source_revision=saved_snapshot.source_revision,
        confirmed_fields=body.confirmed_fields,
        step_corrections=body.step_corrections,
        topology=body.topology,
        confirmed_effects=body.confirmed_effects,
        stages=body.stages,
    )
    request_hash = canonical_hash(request_body.model_dump(mode="json"))
    idempotency_key = hashlib.sha256(request_hash.encode()).hexdigest()

    result = service.evaluate(saved_snapshot, request_body, request_hash)
    try:
        saved_result, replayed = store.put_advisory(result, idempotency_key, request_hash)
    except IdempotencyConflict as error:
        raise HTTPException(status_code=409, detail=str(error)) from error

    # Register in CR repository
    try:
        cr_repo.upsert_cr(
            cr_id=snapshot.source_cr_id,
            source_system=snapshot.source_system,
            source_cr_id=snapshot.source_cr_id,
        )
    except Exception:
        pass

    response.status_code = 200 if replayed else 201
    return saved_result


# ---------------------------------------------------------------------------
# Pipeline status (health of all in-process services)
# ---------------------------------------------------------------------------

@router.get("/status", tags=["cab-workflow"])
def workflow_status(request: Request) -> dict:
    """Returns status of all workflow pipeline components."""
    graph_available = getattr(request.app.state, "graph_available", False)
    advisor_running = False
    try:
        worker = getattr(request.app.state, "advisor_worker", None)
        advisor_running = worker is not None and worker._thread.is_alive()
    except Exception:
        pass

    cr_count = 0
    try:
        cr_repo = request.app.state.cr_repository
        cr_count = len(cr_repo.list_crs())
    except Exception:
        pass

    return {
        "advisor_worker": "running" if advisor_running else "stopped",
        "graph_topology": "ready" if graph_available else "unavailable",
        "cr_registry": "ready",
        "cr_count": cr_count,
        "pipeline": "LINT+CAB_RULES always-on; LLM+IMPACT require configuration",
    }
