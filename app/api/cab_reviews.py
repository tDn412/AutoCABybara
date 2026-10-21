"""CAB Studio: BO decisions, checklist reviews, Check Before evaluation, return outbox and the shadow-mode report."""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, BackgroundTasks, HTTPException, Request

from app.advisor import shadow
from app.advisor.check_before_eval import CheckBeforeEvaluationResponse, evaluate_cr_check_before
from app.advisor.test_evaluation_store import EvaluationReview
from app.api.schemas import EvaluationReviewCreateRequest
from app.compat.bo_review_store import ReviewConflict
from app.cr.schemas import ReviewSaved
from app.notify.outbox import GNOC_RETURN, NETCHAT_NOTIFY, Outbox
from app.api import cab_common as common
from app.api.cab_schemas import OutboxRetry, ReviewRequest

router = APIRouter(tags=["cab-studio-reviews"])


@router.post("/api/crs/{cr_id}/test-evaluation-reviews", response_model=EvaluationReview, status_code=201)
def create_test_evaluation_review(cr_id: str, body: EvaluationReviewCreateRequest,
                                  request: Request) -> EvaluationReview:
    common._check_origin(request)
    try:
        current = common._detail(cr_id, request)
    except KeyError as error:
        raise HTTPException(status_code=404, detail=str(error)) from error
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error)) from error
    snapshot = current["snapshot"]
    if body.snapshot_id != snapshot["snapshot_id"] or body.expected_source_revision != snapshot["source_revision"]:
        raise HTTPException(status_code=409, detail="BO source revision changed")
    actor, reason = body.actor.strip(), body.reason.strip()
    if not actor or len(reason) < 3:
        raise HTTPException(status_code=422, detail="Reviewer and reason are required")
    store = request.app.state.test_evaluation_store
    try:
        return store.append_review(
            body.evaluation_id, cr_id=cr_id,
            source_revision=snapshot["source_revision"],
            decision=body.decision, actor=actor, reason=reason,
        )
    except ValueError as error:
        code = 404 if str(error) == "Test evaluation not found" else 409
        raise HTTPException(status_code=code, detail=str(error)) from error


@router.get("/api/crs/{cr_id}/check-before-evaluations", response_model=CheckBeforeEvaluationResponse)
def get_check_before_evaluations(cr_id: str, request: Request) -> CheckBeforeEvaluationResponse:
    common._check_origin(request)
    try:
        detail = common._detail(cr_id, request)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    mop = detail.get("mop") or {}
    latest = detail.get("latest")
    source_revision = detail.get("snapshot", {}).get("source_revision", "")
    return evaluate_cr_check_before(cr_id, mop, latest_run=latest, source_revision=source_revision)


@router.post("/api/crs/{cr_id}/check-before-evaluations/evaluate", response_model=CheckBeforeEvaluationResponse)
def run_check_before_evaluations(cr_id: str, request: Request) -> CheckBeforeEvaluationResponse:
    common._check_origin(request)
    try:
        detail = common._detail(cr_id, request)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    mop = detail.get("mop") or {}
    latest = detail.get("latest")
    source_revision = detail.get("snapshot", {}).get("source_revision", "")
    return evaluate_cr_check_before(cr_id, mop, latest_run=latest, source_revision=source_revision, force_recheck=True)


@router.get("/api/review-reasons", response_model=dict[str, str])
def review_reasons():
    return common.REJECT_REASONS


def approval_blocker(advisory: dict) -> str | None:
    """Why the BO cannot approve on this result, or None. With the five-step result only blocking problems found by
    code on real data lock approval; one resting on demo DCIM/schedule data is the BO's to confirm (app/advisor/evaluation.py)."""
    evaluation = advisory.get('evaluation') or {}
    if evaluation.get('problems') is not None:
        blocking = [p for p in evaluation['problems'] if p.get('level') == 'BLOCK' and not p.get('demo_data')]
        return f"Còn {len(blocking)} vấn đề chặn trên dữ liệu thật; không thể duyệt." if blocking else None
    blocking = [f for f in advisory.get('findings', []) if f.get('severity') in common.BLOCKING_SEVERITIES]
    return f"Còn {len(blocking)} lỗi mức cao/chặn; không thể duyệt." if blocking else None


@router.post("/api/crs/{cr_id}/review", response_model=ReviewSaved)
async def submit_review(cr_id: str, body: ReviewRequest, request: Request, background: BackgroundTasks):
    common._check_post_origin(request)
    try:
        cr = common._cr_repository(request).get_studio_cr(cr_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail='Không tìm thấy CR.') from exc
    try:
        mop = common._current_mop(cr)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    if body.file_hash != mop["hash"]:
        raise HTTPException(status_code=409, detail="File nguồn đã thay đổi. Tải lại hồ sơ trước khi tiếp tục.")
    decision = body.decision
    note = body.note.strip()
    reason_codes = body.reason_codes or []
    if decision not in common.DECISIONS or len(note) > 4000:
        raise HTTPException(status_code=400, detail="Chọn Duyệt hoặc Không duyệt; nhận xét tối đa 4.000 ký tự.")
    if decision == "REJECTED":
        if (not isinstance(reason_codes, list) or not reason_codes
                or any(code not in common.REJECT_REASONS for code in reason_codes)):
            raise HTTPException(status_code=400, detail="Không duyệt cần chọn ít nhất một lý do hợp lệ.")
        if len(note) < 3:
            raise HTTPException(status_code=400, detail="Không duyệt cần nhận xét từ 3 ký tự.")
    elif decision == "NEEDS_UPDATE" and len(note) < 3:
        raise HTTPException(status_code=400, detail="Cần nhận xét từ 3 ký tự.")
    else:
        reason_codes = []
    current = common._detail(cr_id, request)
    advisory_id = body.advisory_id or None
    source_revision = body.source_revision or None
    if source_revision and source_revision != current['snapshot']['source_revision']:
        raise HTTPException(status_code=409, detail='Hồ sơ nguồn đã thay đổi. Tải lại trước khi ghi nhận.')
    latest_advisory = current.get('autocab', {}).get('latest')
    if advisory_id and (not latest_advisory or latest_advisory.get('advisory_id') != advisory_id or latest_advisory.get('stale')):
        raise HTTPException(status_code=409, detail='Kết quả AutoCAB đã thay đổi. Tải lại trước khi ghi nhận.')
    if decision == "APPROVED":
        if not latest_advisory or latest_advisory.get('stale') or advisory_id != latest_advisory.get('advisory_id'):
            raise HTTPException(status_code=409, detail="Chưa có kết quả AutoCAB mới nhất để duyệt. Chạy đánh giá trước.")
        if (reason := approval_blocker(latest_advisory)):
            raise HTTPException(status_code=409, detail=reason)
    try:
        common._cr_repository(request).save_decision(
            cr_id, current['snapshot']['snapshot_id'], file_hash=mop['hash'],
            run_id=body.run_id, decision=decision, note=note,
            source_revision=current['snapshot']['source_revision'], advisory_id=advisory_id,
            reason_codes=reason_codes, machine_at_decision=shadow.machine_at_decision(latest_advisory))
    except ReviewConflict as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    if decision in ("REJECTED", "NEEDS_UPDATE"):
        outbox = Outbox(common._cr_repository(request).path)
        payload = common._return_payload(cr_id, current, decision, reason_codes, note, advisory_id, latest_advisory)
        for kind in (GNOC_RETURN, NETCHAT_NOTIFY):
            background.add_task(outbox.dispatch, outbox.enqueue(cr_id, kind, payload))
    return {"saved": True, "gnoc_updated": False}


@router.get("/api/shadow-report", response_model=shadow.ShadowReport)
def shadow_report(request: Request):
    """Shadow mode: machine recommendation frozen at each BO decision versus the decision, plus AI-finding labels."""
    common._check_origin(request)
    return shadow.report(common._cr_repository(request), common._advisor_store(request))


@router.get("/api/crs/{cr_id}/outbox", response_model=list[dict[str, Any]])
def cr_outbox(cr_id: str, request: Request):
    common._check_origin(request)
    return Outbox(common._cr_repository(request).path).list(cr_id)


@router.post("/api/crs/{cr_id}/outbox/retry", response_model=OutboxRetry)
def cr_outbox_retry(cr_id: str, request: Request):
    common._check_post_origin(request)
    return {"results": Outbox(common._cr_repository(request).path).retry_open(cr_id)}

