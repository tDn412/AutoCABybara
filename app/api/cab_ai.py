"""CAB Studio: LLM opinion, criteria catalogue and votes, and engineer feedback on AI findings."""
from __future__ import annotations

from typing import Any

from pathlib import Path

from fastapi import APIRouter, HTTPException, Query, Request

from app.advisor import decision_opinion, opinion_experiments
from app.api import cab_common as common
from app.api.cab_schemas import AIFeedbackRequest, CriteriaVoteRequest, Saved
from app.text import msg

router = APIRouter(tags=["cab-studio-ai"])


@router.post("/api/crs/{cr_id}/llm-opinion", response_model=dict[str, Any])
def ask_llm_opinion(cr_id: str, request: Request, strategy: str = Query("structured", pattern="^(global|blocks|agent|structured|standard|thorough|fast)$"),
                    refresh: bool = False):
    """Ask the LLM whether it would approve this CR. Advisory only; records no decision.

    strategy: structured (default = fast: code-verified facts + four LLM questions x2 passes), standard / thorough (full-length answers, adversarial verification; slow), blocks, agent, global.
    Block/agent reading needs the Office files; CRs that only exist as parser output fall back to a global read.
    """
    common._check_post_origin(request)
    try:
        text, revision = common._opinion_source(cr_id, request)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=msg("api.common.cr_not_found")) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    store = decision_opinion.OpinionStore(common._cr_repository(request).path)
    if not refresh and (hit := store.cached(cr_id, revision, strategy)):
        return {**hit, "cached": True}
    cr = common._cr_repository(request).get_studio_cr(cr_id)
    folder = Path(cr["path"]) if cr.get("path") else None
    if strategy != "global" and cr["origin"] == "LOCAL_FOLDER" and folder and folder.is_dir():
        run = {"agent": opinion_experiments.ask_agent, "blocks": opinion_experiments.ask_blocks_then_global, "structured": decision_opinion.ask_preset, "standard": lambda f: decision_opinion.ask_preset(f, "standard"), "thorough": lambda f: decision_opinion.ask_preset(f, "thorough"), "fast": lambda f: decision_opinion.ask_preset(f, "fast")}[strategy]
        result = run(folder)
    else:
        result = {**decision_opinion.ask(text), "strategy": "global"}
    return store.save(cr_id, revision, result)


@router.post("/api/crs/{cr_id}/criteria-vote", response_model=dict[str, Any])
async def criteria_vote(cr_id: str, body: CriteriaVoteRequest, request: Request):
    """BO answers one criterion for this CR (Required / Not applicable / Contextual). Latest answer per CR counts once. Returns the updated queue."""
    common._check_post_origin(request)
    try:
        common._cr_repository(request).get_studio_cr(cr_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=msg("api.common.cr_not_found")) from exc
    store = common._criteria_store(request)
    try:
        store.vote(body.criterion_id, cr_id, body.choice, body.actor, body.advisory_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=msg("api.common.criterion_not_found")) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=msg("api.cab_ai.invalid_choice")) from exc
    return common._detail(cr_id, request)["autocab"]["criteria_queue"]


@router.get("/api/criteria", response_model=list[dict[str, Any]])
def criteria_catalog(request: Request):
    common._check_origin(request)
    store = common._criteria_store(request)
    return [{**c, "status": store.status(c["id"])} for c in store.list()]


@router.post("/api/crs/{cr_id}/ai-feedback", response_model=Saved)
async def ai_feedback(cr_id: str, body: AIFeedbackRequest, request: Request):
    """Engineer marks an AI finding correct (TRUE) or wrong (FALSE). Label only; changes no result and no decision."""
    common._check_post_origin(request)
    try:
        common._cr_repository(request).get_studio_cr(cr_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=msg("api.common.cr_not_found")) from exc
    advisory_id, finding_id = body.advisory_id, body.finding_id
    if not advisory_id or not finding_id.startswith("ai:") or body.verdict not in ("TRUE", "FALSE"):
        raise HTTPException(status_code=400, detail=msg("api.cab_ai.vote_fields_required"))
    decision_opinion.FeedbackStore(common._cr_repository(request).path).add(cr_id, advisory_id, finding_id, body.verdict, body.actor, body.note)
    return {"saved": True}


@router.get("/api/crs/{cr_id}/llm-opinion", response_model=list[dict[str, Any]])
def list_llm_opinions(cr_id: str, request: Request):
    common._check_origin(request)
    return decision_opinion.OpinionStore(common._cr_repository(request).path).list(cr_id)

