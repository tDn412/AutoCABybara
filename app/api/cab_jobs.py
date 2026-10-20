"""CAB Studio: AutoCAB advisory jobs (enqueue, status, events, log) and BO corrections to the review overlay."""
from __future__ import annotations

from typing import Any

import json
import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from fastapi.responses import StreamingResponse

from app.advisor.store import AdvisorStore
from app.advisor.versions import current_versions
from app.compat.bo_review_store import ReviewConflict
from app.cr import detail as cr_detail
from app.cr.schemas import JobEvents, JobHistory, PortalJob
from app.api import cab_common as common
from app.connectors import dcim, schedule
from app.api.cab_schemas import CorrectionRequest, EnqueueJobRequest

router = APIRouter(tags=["cab-studio-jobs"])


@router.get("/api/crs/{cr_id}/autocab/jobs/{job_id}", response_model=PortalJob, response_model_exclude_unset=True)
def get_autocab_job(cr_id: str, job_id: str, request: Request,
                    advisor_store: AdvisorStore = Depends(common._advisor_store)):
    common._check_origin(request)
    ref = common._cr_repository(request).get_job_reference(cr_id, job_id)
    if not ref:
        raise HTTPException(status_code=404, detail="Không tìm thấy tác vụ AutoCAB của CR này.")
    job = advisor_store.get_job(job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="Advisory job not found in store.")

    job_dict = job.model_dump(mode="json")
    job_dict["queue"] = advisor_store.queue_state(job_id)
    try:
        snapshot, review = common._job_freshness(cr_id, request)
        job_dict["stale"] = cr_detail.is_stale(ref, job_dict.get("advisory"), snapshot, review, current_versions())
    except (KeyError, ValueError):
        job_dict['stale'] = True
    return job_dict


@router.get('/api/crs/{cr_id}/autocab/jobs', response_model=JobHistory, response_model_exclude_unset=True)
def list_autocab_jobs(cr_id: str, request: Request,
                      advisor_store: AdvisorStore = Depends(common._advisor_store)):
    common._check_origin(request)
    try:
        snapshot, review = common._job_freshness(cr_id, request)
    except KeyError:
        raise HTTPException(404, 'Không tìm thấy CR.')
    versions = current_versions()
    jobs = []
    for ref in common._cr_repository(request).list_jobs(cr_id):
        job = advisor_store.get_job(ref['job_id'])
        if job is None:
            continue
        item = job.model_dump(mode='json')
        item['stale'] = cr_detail.is_stale(ref, item.get('advisory'), snapshot, review, versions)
        jobs.append(item)
    return {'jobs': jobs}


@router.get('/api/crs/{cr_id}/autocab/jobs/{job_id}/events', response_model=JobEvents)
def autocab_events(cr_id: str, job_id: str, request: Request,
                   after_seq: int = Query(0, ge=0), limit: int = Query(100, ge=1, le=500),
                   advisor_store: AdvisorStore = Depends(common._advisor_store)):
    common._check_origin(request)
    common._require_cr_job(cr_id, job_id, common._cr_repository(request))
    events = advisor_store.events(job_id, after_seq, limit)
    return {'events': events, 'next_seq': events[-1]['seq'] if events else after_seq,
            'has_more': len(events) == limit}


@router.get('/api/crs/{cr_id}/autocab/jobs/{job_id}/log-export', response_class=StreamingResponse)
def autocab_log_export(cr_id: str, job_id: str, request: Request,
                       advisor_store: AdvisorStore = Depends(common._advisor_store)):
    common._check_origin(request)
    common._require_cr_job(cr_id, job_id, common._cr_repository(request))

    def lines():
        cursor = 0
        while True:
            events = advisor_store.events(job_id, cursor, 500)
            if not events:
                break
            for event in events:
                yield f"{event['timestamp']} [{event['level']}] {event['step']} ({event['code']}): {event['message']}\n"
            cursor = events[-1]['seq']

    return StreamingResponse(lines(), media_type='text/plain; charset=utf-8',
                             headers={'Content-Disposition': 'attachment; filename="autocab-log.txt"'})


@router.post("/api/crs/{cr_id}/autocab/jobs", response_model=PortalJob, response_model_exclude_unset=True)
async def enqueue_autocab_job(
    cr_id: str, body: EnqueueJobRequest, request: Request,
    advisor_store: AdvisorStore = Depends(common._advisor_store),
):
    common._check_post_origin(request)
    try:
        current = common._detail(cr_id, request)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    snapshot = current["snapshot"]
    if body.source_revision != snapshot["source_revision"]:
        raise HTTPException(
            status_code=409,
            detail="Hồ sơ nguồn đã thay đổi. Tải lại CR trước khi phân tích.",
        )
    review_state = current["autocab"]["review"]
    # Store snapshot in advisor store
    from app.advisor.models import BOSnapshot
    from app.advisor.service import canonical_hash
    from app.advisor.store import SnapshotConflict
    bo_snapshot = BOSnapshot.model_validate(snapshot)
    hash_payload = bo_snapshot.model_dump(mode="json")
    hash_payload.pop("captured_at", None)
    payload_hash = canonical_hash(hash_payload)
    try:
        saved_snapshot, _ = advisor_store.put_snapshot(bo_snapshot, payload_hash)
    except SnapshotConflict:
        saved_snapshot = bo_snapshot

    from app.advisor.models import AdvisoryCreateRequest
    from app.advisor.store import IdempotencyConflict, QueueFull
    import hashlib as _hashlib
    advisory_request = AdvisoryCreateRequest(
        snapshot_id=saved_snapshot.snapshot_id,
        expected_source_revision=saved_snapshot.source_revision,
        review_revision=review_state.get("revision", 0),
        confirmed_fields=review_state.get("fields", {}),
        step_corrections=review_state.get("steps", {}),
        topology=review_state.get("topology"),
        confirmed_effects=review_state.get("effects", {}),
        # demo connectors (DCIM/NIMS inventory, GNOC schedule) stand in until the BO enters its own sources
        coordination=review_state.get("coordination") or schedule.offline_coordination(dcim.inventory()),
        inventory=None if review_state.get("topology") else dcim.document(),
        evaluation_versions=current_versions(),
        # "LLM" (per-step phase labels) is not run by default: measured on 7 real CRs it agreed with the parser on
        # 93.6% of 12,689 steps, the rest were mostly LLM errors, and no check reads its labels.
        stages=["DOCS", "LINT", "CAB_RULES", "IMPACT", "UNIT_REVIEW", "AI_REVIEW"],
    )
    from app.advisor.service import canonical_hash as ch
    request_hash = ch(advisory_request.model_dump(mode="json"))
    idempotency_key = _hashlib.sha256(request_hash.encode()).hexdigest()
    # Repeated clicks reuse an active job; a deliberate rerun gets a new identity.
    if body.rerun:
        active_refs = common._cr_repository(request).list_jobs(cr_id)
        existing = next((item for ref in active_refs if (item := advisor_store.get_job(ref['job_id'])) and item.status in {'QUEUED','RUNNING'}), None)
        if existing:
            return existing.model_dump(mode='json')
        idempotency_key += ':' + uuid.uuid4().hex


    try:
        job, replayed = advisor_store.enqueue_job(advisory_request, idempotency_key, request_hash)
    except IdempotencyConflict:
        job = advisor_store.get_job_by_key(idempotency_key)
        replayed = True
    except QueueFull as exc:
        raise HTTPException(status_code=429, detail=str(exc))

    job_dict = job.model_dump(mode="json")
    common._cr_repository(request).register_job(cr_id, job_dict)
    status_code = 202 if job.status in ("QUEUED", "RUNNING") else 200
    return Response(
        content=json.dumps(job_dict, ensure_ascii=False),
        status_code=status_code,
        media_type="application/json",
    )


@router.post("/api/crs/{cr_id}/autocab/corrections", response_model=dict[str, Any], status_code=201)
async def submit_correction(
    cr_id: str, body: CorrectionRequest, request: Request,
    advisor_store: AdvisorStore = Depends(common._advisor_store),
):
    common._check_post_origin(request)
    try:
        current = common._detail(cr_id, request)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    if body.snapshot_id != current["snapshot"]["snapshot_id"]:
        raise HTTPException(status_code=409, detail="Phiên bản hồ sơ đã thay đổi.")
    value = body.value
    if body.kind in ("FIELD_CONFIRM", "TOPOLOGY_IMPORT", "COORDINATION_IMPORT"):
        from app.advisor.cab_adapter import confirmed_values
        from app.advisor.topology import OfflineTopology
        from pydantic import ValidationError
        kind = body.kind
        if kind == "FIELD_CONFIRM":
            if not isinstance(value, dict):
                raise HTTPException(status_code=422, detail="Trường CAB cần giá trị và danh sách dẫn chứng.")
            _, errors = confirmed_values({body.target: {**value, "state": "CONFIRMED"}})
            if errors:
                raise HTTPException(status_code=422, detail=str(errors))
        elif kind == "TOPOLOGY_IMPORT":
            try:
                value = OfflineTopology.model_validate(value).model_dump(mode="json")
            except ValidationError:
                raise HTTPException(status_code=422, detail="Topology không hợp lệ.")
        elif kind == "COORDINATION_IMPORT":
            from app.advisor.coordination import OfflineCoordination
            try:
                value = OfflineCoordination.model_validate(value).model_dump(mode="json")
            except ValidationError:
                raise HTTPException(status_code=422, detail="Lịch CR không hợp lệ: cần phiên bản, nguồn, thời gian có múi giờ và bằng chứng.")
        current = common._detail(cr_id, request)
        if body.snapshot_id != current["snapshot"]["snapshot_id"]:
            raise HTTPException(status_code=409, detail="Hồ sơ thay đổi trong lúc kiểm tra dữ liệu. Tải lại CR.")
    try:
        result = common._cr_repository(request).append_correction(
            current['snapshot'], expected_revision=body.expected_revision,
            actor=body.actor, reason=body.reason, kind=body.kind,
            target=body.target, value=value,
            advisory=current['autocab']['latest'])
    except ReviewConflict as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return Response(
        content=json.dumps(result, ensure_ascii=False),
        status_code=201,
        media_type="application/json",
    )

