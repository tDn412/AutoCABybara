"""CAB Studio: GNOC general information pasted by the BO and its 5W1H brief."""
from __future__ import annotations

from fastapi import APIRouter, BackgroundTasks, HTTPException, Query, Request
from pydantic import BaseModel, Field

from app.api import cab_common as common
from app.compat import gnoc_source
from app.cr import detail as cr_detail
from app.cr import general_info as gi
from app.cr.brief import CRBrief, GeneralInfo, build_brief
from app.llm import gateway
from app.text import msg

router = APIRouter(tags=["cab-studio-brief"])


class GeneralInfoSave(GeneralInfo):
    actor: str = Field(min_length=1, max_length=120, description=msg("api.cab_brief.actor_description"))


class GeneralInfoView(BaseModel):
    latest: dict | None
    history: list[dict]
    defaults: dict[str, str] = Field(description="Values already known for this CR, to prefill the form")


def _store(request: Request) -> gi.GeneralInfoStore:
    return gi.GeneralInfoStore(common._cr_repository(request).path)


def _cr(cr_id: str, request: Request) -> dict:
    try:
        return common._cr_repository(request).get_studio_cr(cr_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=msg("api.common.cr_not_found")) from exc


def _mop_nodes(cr: dict, locator) -> list[str]:
    try:
        return [n.get("name", "") for n in cr_detail.parsed_source(cr, locator)["mop"].get("nodes", [])]
    except (ValueError, KeyError, OSError):
        return []  # the brief does not need the MOP; only the node cross-check does


def brief_for(cr_id: str, repo, locator) -> tuple[CRBrief, gi.GeneralInfoStore]:
    """BO-entered information wins; otherwise the CR's GNOC record is used as is. Also used by the evaluation job."""
    cr, store = repo.get_studio_cr(cr_id), gi.GeneralInfoStore(repo.path)
    entry = store.latest(cr_id)
    pulled = None if entry else gnoc_source.general_info(cr_id)
    raw = entry["info"] if entry else pulled
    info = GeneralInfo.model_validate(raw) if raw else None
    brief = build_brief(cr_id, info, _mop_nodes(cr, locator) if info else [])
    if entry:
        brief.info_id, brief.entered_by, brief.entered_at = entry["id"], entry["actor"], entry["created_at"]
        brief.source = "BO_ENTERED"
    elif pulled:
        brief.source = "GNOC_API"
        brief.entered_by = gnoc_source.SOURCE_LABEL
    if info:
        brief = gi.apply(brief, store.llm_state(brief.input_hash, gateway.settings().model))
    return brief, store


def _brief(cr_id: str, request: Request) -> tuple[CRBrief, gi.GeneralInfoStore]:
    _cr(cr_id, request)  # 404 for an unknown CR
    return brief_for(cr_id, common._cr_repository(request), common._locator())


def _start_condense(brief: CRBrief, store: gi.GeneralInfoStore, background: BackgroundTasks, refresh: bool) -> CRBrief:
    model = gateway.settings().model
    if brief.status == "NOT_AVAILABLE" or not gateway.settings().configured:
        return brief
    if store.claim(brief.input_hash, model, refresh=refresh):
        background.add_task(gi.run, store, brief.model_copy(deep=True), model)
        brief.llm = {"status": "PENDING", "model": model}
    return brief


@router.get("/api/crs/{cr_id}/general-info", response_model=GeneralInfoView)
def get_general_info(cr_id: str, request: Request):
    common._check_origin(request)
    cr = _cr(cr_id, request)
    store = _store(request)
    defaults = {"title": cr.get("title", ""), "creator": cr.get("creator", ""), "creator_unit": cr.get("unit", ""),
                "cr_start": cr.get("start_at", ""), "cr_end": cr.get("end_at", "")}
    defaults |= {k: v for k, v in (gnoc_source.general_info(cr_id) or {}).items() if v}
    return {"latest": store.latest(cr_id), "history": store.history(cr_id), "defaults": {k: str(v or "") for k, v in defaults.items()}}


@router.post("/api/crs/{cr_id}/general-info", response_model=CRBrief, status_code=201)
def save_general_info(cr_id: str, body: GeneralInfoSave, request: Request, background: BackgroundTasks):
    """Store the pasted GNOC information (append-only) and start the LLM shortening in the background."""
    common._check_post_origin(request)
    cr = _cr(cr_id, request)
    store = _store(request)
    store.save(cr_id, GeneralInfo.model_validate(body.model_dump(exclude={"actor"})), body.actor.strip(), cr.get("source_revision", ""))
    brief, store = _brief(cr_id, request)
    return _start_condense(brief, store, background, refresh=False)


@router.get("/api/crs/{cr_id}/brief", response_model=CRBrief)
def get_brief(cr_id: str, request: Request, background: BackgroundTasks):
    """Briefs pulled from GNOC are shortened by the LLM on first view (cached per input)."""
    common._check_origin(request)
    brief, store = _brief(cr_id, request)
    if brief.source == "GNOC_API" and brief.llm.get("status") == "NOT_REQUESTED":
        brief = _start_condense(brief, store, background, refresh=False)
    return brief


@router.post("/api/crs/{cr_id}/brief/condense", response_model=CRBrief, status_code=202)
def condense_brief(cr_id: str, request: Request, background: BackgroundTasks, refresh: bool = Query(False)):
    """(Re)run the LLM shortening. Returns at once with llm.status PENDING; poll GET /brief."""
    common._check_post_origin(request)
    brief, store = _brief(cr_id, request)
    if brief.status == "NOT_AVAILABLE":
        raise HTTPException(status_code=409, detail=msg("api.cab_brief.no_general_info"))
    if not gateway.settings().configured:
        raise HTTPException(status_code=503, detail=msg("api.cab_brief.llm_not_configured"))
    return _start_condense(brief, store, background, refresh=refresh)
