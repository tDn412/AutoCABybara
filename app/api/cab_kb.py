"""CAB Studio: BO feedback for the knowledge base (verdict on a CR and general applicability of a criterion)."""
from __future__ import annotations

from fastapi import APIRouter, HTTPException, Request

from app.api import cab_common as common
from app.api.cab_schemas import KBApplicabilityRequest, KBFeedbackSaved, KBVerdictRequest
from app.capabilities.runtime import CRRuntime
from app.kb.context_features import features as cr_features
from app.kb.feedback import FeedbackError, KBStore
from app.kb.schemas import bucket_keys
from app.text import msg

router = APIRouter(tags=["cab-studio-kb"])


def _context(cr_id: str, request: Request, criterion_id: str):
    repo = common._cr_repository(request)
    try:
        record = repo.get_studio_cr(cr_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=msg("api.common.cr_not_found")) from exc
    criteria = common._criteria_store(request)
    if criteria.get(criterion_id) is None:
        raise HTTPException(status_code=404, detail=msg("api.common.criterion_not_found"))
    try:
        runtime = CRRuntime(record, common._locator(), repo, repo.path)
        return repo, cr_features(runtime.ctx, runtime.inventory)
    except (ValueError, KeyError, OSError) as exc:
        raise HTTPException(status_code=409, detail=msg("api.cab_kb.cr_read_failed", error=exc)) from exc


@router.post("/api/crs/{cr_id}/criteria/{criterion_id}/verdict", response_model=KBFeedbackSaved)
async def kb_verdict(cr_id: str, criterion_id: str, body: KBVerdictRequest, request: Request):
    """BO concludes this criterion for this CR. A conclusion that differs from the machine's needs a reason."""
    common._check_post_origin(request)
    repo, features = _context(cr_id, request, criterion_id)
    latest = common._detail(cr_id, request).get("autocab", {}).get("latest")
    if not latest or latest.get("stale") or latest.get("advisory_id") != body.advisory_id:
        raise HTTPException(status_code=409, detail=msg("api.cab_kb.result_stale"))
    row = next((r for r in (latest.get("ai_review") or {}).get("scoreboard", []) if r.get("criterion_id") == criterion_id), {})
    try:
        KBStore(repo.path).record_verdict(criterion_id, cr_id, features, bo_verdict=body.bo_verdict, machine_verdict=row.get("verdict"),
                                          machine_method=row.get("method"), reason=body.reason, actor=body.actor, advisory_id=body.advisory_id)
    except FeedbackError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return {"saved": True, "buckets": bucket_keys(features)}


@router.post("/api/crs/{cr_id}/criteria/{criterion_id}/applicability", response_model=KBFeedbackSaved)
async def kb_applicability(cr_id: str, criterion_id: str, body: KBApplicabilityRequest, request: Request):
    """BO answers whether the criterion applies in general to this kind of CR. 'Contextual' must name the feature it depends on."""
    common._check_post_origin(request)
    repo, features = _context(cr_id, request, criterion_id)
    try:
        KBStore(repo.path).record_applicability(criterion_id, cr_id, features, choice=body.choice, depends_on=body.depends_on,
                                                reason=body.reason, actor=body.actor)
    except FeedbackError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    # keep the current "BO has to decide" list working until the UI moves to the new API (1.3)
    common._criteria_store(request).vote(criterion_id, cr_id, body.choice, body.actor)
    return {"saved": True, "buckets": bucket_keys(features)}
