"""CAB Studio: phản hồi của BO cho kho tri thức (kết luận trên CR và tính áp dụng chung của tiêu chí)."""
from __future__ import annotations

from fastapi import APIRouter, HTTPException, Request

from app.api import cab_common as common
from app.api.cab_schemas import KBApplicabilityRequest, KBFeedbackSaved, KBVerdictRequest
from app.capabilities.runtime import CRRuntime
from app.kb.context_features import features as cr_features
from app.kb.feedback import FeedbackError, KBStore
from app.kb.schemas import bucket_keys

router = APIRouter(tags=["cab-studio-kb"])


def _context(cr_id: str, request: Request, criterion_id: str):
    repo = common._cr_repository(request)
    try:
        record = repo.get_studio_cr(cr_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail="Không tìm thấy CR.") from exc
    criteria = common._criteria_store(request)
    if criteria.get(criterion_id) is None:
        raise HTTPException(status_code=404, detail="Không tìm thấy tiêu chí.")
    try:
        runtime = CRRuntime(record, common._locator(), repo, repo.path)
        return repo, cr_features(runtime.ctx, runtime.inventory)
    except (ValueError, KeyError, OSError) as exc:
        raise HTTPException(status_code=409, detail=f"Không đọc được hồ sơ CR: {exc}") from exc


@router.post("/api/crs/{cr_id}/criteria/{criterion_id}/verdict", response_model=KBFeedbackSaved)
async def kb_verdict(cr_id: str, criterion_id: str, body: KBVerdictRequest, request: Request):
    """BO kết luận tiêu chí này cho CR này. Khác kết luận của máy thì phải ghi lý do."""
    common._check_post_origin(request)
    repo, features = _context(cr_id, request, criterion_id)
    latest = common._detail(cr_id, request).get("autocab", {}).get("latest")
    if not latest or latest.get("stale") or latest.get("advisory_id") != body.advisory_id:
        raise HTTPException(status_code=409, detail="Kết quả AutoCAB đã thay đổi hoặc đã cũ. Tải lại trước khi ghi nhận.")
    row = next((r for r in (latest.get("ai_review") or {}).get("scoreboard", []) if r.get("criterion_id") == criterion_id), {})
    try:
        KBStore(repo.path).record_verdict(criterion_id, cr_id, features, bo_verdict=body.bo_verdict, machine_verdict=row.get("verdict"),
                                          machine_method=row.get("method"), reason=body.reason, actor=body.actor, advisory_id=body.advisory_id)
    except FeedbackError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return {"saved": True, "buckets": bucket_keys(features)}


@router.post("/api/crs/{cr_id}/criteria/{criterion_id}/applicability", response_model=KBFeedbackSaved)
async def kb_applicability(cr_id: str, criterion_id: str, body: KBApplicabilityRequest, request: Request):
    """BO trả lời tiêu chí có áp dụng chung cho loại CR này không. 'Tùy' thì phải nêu tùy vào đặc trưng nào."""
    common._check_post_origin(request)
    repo, features = _context(cr_id, request, criterion_id)
    try:
        KBStore(repo.path).record_applicability(criterion_id, cr_id, features, choice=body.choice, depends_on=body.depends_on,
                                                reason=body.reason, actor=body.actor)
    except FeedbackError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    # giữ danh sách "BO cần quyết định" hiện tại hoạt động cho tới khi giao diện chuyển sang API mới (1.3)
    common._criteria_store(request).vote(criterion_id, cr_id, body.choice, body.actor)
    return {"saved": True, "buckets": bucket_keys(features)}
