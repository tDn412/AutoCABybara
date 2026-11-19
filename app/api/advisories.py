from __future__ import annotations

import hmac
import os

from fastapi import APIRouter, Depends, Header, HTTPException, Request, Response, status

from app.advisor.models import AdvisoryCreateRequest, AdvisoryJob, AdvisoryResult, BOSnapshot
from app.advisor.service import AdvisorService, canonical_hash
from app.advisor.store import AdvisorStore, IdempotencyConflict, QueueFull, SnapshotConflict
from app.text import msg


router = APIRouter(prefix="/api/v1", tags=["bo-advisor"])


def require_service_token(authorization: str | None = Header(default=None)) -> None:
    expected = os.getenv("AUTOCAB_ADVISOR_TOKEN", "").strip()
    if not expected:
        raise HTTPException(status_code=503, detail="AUTOCAB_ADVISOR_TOKEN is not configured")
    supplied = authorization.removeprefix("Bearer ").strip() if authorization else ""
    if not hmac.compare_digest(supplied, expected):
        raise HTTPException(status_code=401, detail="Invalid advisor service token")


def get_store(request: Request) -> AdvisorStore:
    return request.app.state.advisor_store


def get_service(request: Request) -> AdvisorService:
    return request.app.state.advisor_service


@router.get('/review-schema', dependencies=[Depends(require_service_token)])
def review_schema():
    from app.rules.cab_models import CREvaluationRequest
    from app.advisor.cab_adapter import GROUP_INPUTS
    return {'schema': CREvaluationRequest.model_json_schema(),
            'groups': {key: list(value) for key, value in GROUP_INPUTS.items()}}


@router.post('/validate-review', dependencies=[Depends(require_service_token)])
def validate_review(body: dict):
    from app.advisor.cab_adapter import confirmed_values
    from app.advisor.topology import OfflineTopology
    from pydantic import ValidationError
    kind, value = body.get('kind'), body.get('value')
    if kind == 'FIELD_CONFIRM':
        if not isinstance(value, dict):
            raise HTTPException(422, 'Field value must be an object')
        _, errors = confirmed_values({body.get('target'): {**value, 'state': 'CONFIRMED'}})
        if errors:
            raise HTTPException(422, str(errors))
        return value
    if kind == 'TOPOLOGY_IMPORT':
        try:
            return OfflineTopology.model_validate(value).model_dump(mode='json')
        except ValidationError:
            raise HTTPException(422, msg("api.advisories.invalid_topology"))
    raise HTTPException(422, 'Unsupported validation kind')


@router.post("/bo-snapshots", response_model=BOSnapshot, dependencies=[Depends(require_service_token)])
def create_snapshot(snapshot: BOSnapshot, response: Response, store: AdvisorStore = Depends(get_store)) -> BOSnapshot:
    hash_payload = snapshot.model_dump(mode="json")
    # captured_at records when a host serialized an otherwise identical snapshot;
    # it is deliberately outside the immutable source/parse identity.
    hash_payload.pop("captured_at", None)
    payload_hash = canonical_hash(hash_payload)
    try:
        saved, replayed = store.put_snapshot(snapshot, payload_hash)
    except SnapshotConflict as error:
        raise HTTPException(status_code=409, detail=str(error)) from error
    response.status_code = status.HTTP_200_OK if replayed else status.HTTP_201_CREATED
    return saved


@router.post("/advisories", response_model=AdvisoryResult, status_code=201, dependencies=[Depends(require_service_token)])
def create_advisory(
    request_body: AdvisoryCreateRequest, response: Response,
    idempotency_key: str = Header(alias="Idempotency-Key", min_length=8, max_length=200),
    store: AdvisorStore = Depends(get_store), service: AdvisorService = Depends(get_service),
) -> AdvisoryResult:
    snapshot = store.get_snapshot(request_body.snapshot_id)
    if snapshot is None:
        raise HTTPException(status_code=404, detail="BO snapshot not found")
    if snapshot.source_revision != request_body.expected_source_revision:
        raise HTTPException(status_code=409, detail="BO source revision changed")
    request_hash = canonical_hash(request_body.model_dump(mode="json"))
    result = service.evaluate(snapshot, request_body, request_hash)
    try:
        saved, replayed = store.put_advisory(result, idempotency_key, request_hash)
    except IdempotencyConflict as error:
        raise HTTPException(status_code=409, detail=str(error)) from error
    response.status_code = status.HTTP_200_OK if replayed else status.HTTP_201_CREATED
    return saved


@router.post("/advisory-jobs", response_model=AdvisoryJob, status_code=202, dependencies=[Depends(require_service_token)])
def create_advisory_job(
    request_body: AdvisoryCreateRequest, response: Response,
    idempotency_key: str = Header(alias="Idempotency-Key", min_length=8, max_length=200),
    store: AdvisorStore = Depends(get_store),
) -> AdvisoryJob:
    snapshot = store.get_snapshot(request_body.snapshot_id)
    if snapshot is None:
        raise HTTPException(status_code=404, detail="BO snapshot not found")
    if snapshot.source_revision != request_body.expected_source_revision:
        raise HTTPException(status_code=409, detail="BO source revision changed")
    request_hash = canonical_hash(request_body.model_dump(mode="json"))
    try:
        job, replayed = store.enqueue_job(request_body, idempotency_key, request_hash)
    except IdempotencyConflict as error:
        raise HTTPException(status_code=409, detail=str(error)) from error
    except QueueFull as error:
        raise HTTPException(status_code=429, detail=str(error)) from error
    response.status_code = status.HTTP_200_OK if replayed else status.HTTP_202_ACCEPTED
    return job


@router.get("/advisory-jobs/{job_id}", response_model=AdvisoryJob, dependencies=[Depends(require_service_token)])
def get_advisory_job(job_id: str, store: AdvisorStore = Depends(get_store)) -> AdvisoryJob:
    job = store.get_job(job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="Advisory job not found")
    return job


@router.get("/advisories/{advisory_id}", response_model=AdvisoryResult, dependencies=[Depends(require_service_token)])
def get_advisory(advisory_id: str, store: AdvisorStore = Depends(get_store)) -> AdvisoryResult:
    result = store.get_advisory(advisory_id)
    if result is None:
        raise HTTPException(status_code=404, detail="Advisory not found")
    return result
