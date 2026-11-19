"""Capabilities over HTTP: overview, blast radius, scenario review, chat, MCP endpoints and the NetChat bot stub.

Every handler builds a CRRuntime and calls the shared capability modules, so REST, chat tools and MCP give the
same answers. The MCP endpoints and the NetChat webhook are local-only like the rest of CAB Studio.
"""
from __future__ import annotations

import asyncio
import json
import os
import re
from datetime import date
from concurrent.futures import ThreadPoolExecutor
from typing import Any

from fastapi import APIRouter, BackgroundTasks, Header, HTTPException, Request
from fastapi.responses import StreamingResponse

from app.api import cab_common as common
from app.api.cab_schemas import ChatRequest, ImpactSimulation, NetChatMessage, ScenarioReviewStart
from app.capabilities import impact_map, registry, scenario_review
from app.capabilities.runtime import CRRuntime
from app.capabilities.schemas import BlastRadius, CapabilityInfo, ChatAnswer, ImpactMap, LiveEvent, NetChatReply, Overview, ScenarioReview
from app.channels import mcp
from app.chat import service as chat_service
from app.chat import workspace as workspace_chat
from app.connectors import dcim, dcim_live, netchat, vipa
from app.llm import gateway
from app.text import msg

router = APIRouter(tags=["cab-studio-capabilities"])


def _runtime(cr_id: str, request: Request) -> CRRuntime:
    repo = common._cr_repository(request)
    try:
        cr = repo.get_studio_cr(cr_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=msg("api.common.cr_not_found")) from exc
    return CRRuntime(cr, common._locator(), repo, repo.path)


def _guard(fn, *args):
    try:
        return fn(*args)
    except ValueError as exc:  # parser / sync errors of the CR files
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/api/capabilities", response_model=list[CapabilityInfo])
def list_capabilities(request: Request):
    common._check_origin(request)
    return registry.catalogue()


@router.get("/api/crs/{cr_id}/overview", response_model=Overview)
def get_overview(cr_id: str, request: Request):
    common._check_origin(request)
    rt = _runtime(cr_id, request)
    return _guard(rt.overview)


@router.get("/api/crs/{cr_id}/blast-radius", response_model=BlastRadius)
def get_blast_radius(cr_id: str, request: Request):
    common._check_origin(request)
    rt = _runtime(cr_id, request)
    blast = _guard(lambda: rt.blast)
    if blast is None:
        raise HTTPException(status_code=409, detail=msg("api.cab_capabilities.no_dcim_source"))
    return blast


@router.get("/api/crs/{cr_id}/scenario-review", response_model=ScenarioReview)
def get_scenario_review(cr_id: str, request: Request):
    common._check_origin(request)
    rt = _runtime(cr_id, request)
    return _guard(rt.scenario_review)


def _run_reviews(jobs: list[tuple], cache, model: str) -> None:
    with ThreadPoolExecutor(max_workers=max(1, gateway.MAX_CONCURRENCY)) as pool:
        for unit, payload, key in jobs:
            pool.submit(scenario_review.run_llm, cache, unit, payload, key, model)


@router.post("/api/crs/{cr_id}/scenario-review", response_model=ScenarioReview, status_code=202)
def start_scenario_review(cr_id: str, body: ScenarioReviewStart, request: Request, background: BackgroundTasks):
    """Start the AI review of the given units (all task units when empty); poll GET for results."""
    common._check_post_origin(request)
    if not gateway.settings().configured:
        raise HTTPException(status_code=503, detail=msg("api.cab_capabilities.llm_not_configured"))
    rt = _runtime(cr_id, request)
    jobs = _guard(scenario_review.start_llm, rt.ctx, rt.inventory, rt.review_cache, body.unit_ids, body.refresh)
    if jobs:
        background.add_task(_run_reviews, jobs, rt.review_cache, gateway.settings().model)
    return {**rt.scenario_review(), "started": len(jobs)}


@router.post("/api/crs/{cr_id}/chat", response_model=ChatAnswer)
def chat(cr_id: str, body: ChatRequest, request: Request):
    common._check_post_origin(request)
    if body.messages[-1].role != "user":
        raise HTTPException(status_code=422, detail=msg("api.cab_capabilities.last_message_must_be_user"))
    rt = _runtime(cr_id, request)
    _guard(lambda: rt.ctx)
    return chat_service.answer(rt, [m.model_dump() for m in body.messages])


def _workspace_turn(body: ChatRequest, request: Request):
    common._check_post_origin(request)
    if body.messages[-1].role != "user":
        raise HTTPException(status_code=422, detail=msg("api.cab_capabilities.last_message_must_be_user"))
    ws = workspace_chat.Workspace(common._cr_repository(request), common._locator())
    return workspace_chat.stream(ws, [m.model_dump() for m in body.messages], date.today().isoformat())


@router.post("/api/chat", response_model=ChatAnswer)
def workspace_chat_answer(body: ChatRequest, request: Request):
    """Chat over all CRs, DCIM and QD 1703 (Overview page)."""
    return chat_service.final(_workspace_turn(body, request))


@router.post("/api/chat/stream", response_class=StreamingResponse)
def workspace_chat_stream(body: ChatRequest, request: Request):
    """Same as /api/chat as server-sent events: one 'tool' event per lookup, then the 'answer' event."""
    events = _workspace_turn(body, request)

    def lines():
        for event in events:
            yield f"event: {event['type']}\ndata: {json.dumps(event, ensure_ascii=False, default=str)}\n\n"

    return StreamingResponse(lines(), media_type="text/event-stream", headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


@router.post("/api/mcp/vipa", response_model=dict[str, Any])
def mcp_vipa(message: dict[str, Any], request: Request):
    """VIPA demo as an MCP server (JSON-RPC 2.0 over HTTP POST)."""
    common._check_origin(request)
    if not vipa.enabled():
        raise HTTPException(status_code=503, detail=msg("api.cab_capabilities.vipa_disabled"))
    return mcp.handle(message, "vipa-demo", vipa.TOOLS, vipa.VipaMock(dcim.inventory()).call) or {}


@router.post("/api/mcp/autocab", response_model=dict[str, Any])
def mcp_autocab(message: dict[str, Any], request: Request):
    """AutoCAB capabilities as an MCP server; every tool takes cr_id."""
    common._check_origin(request)

    def call(name: str, args: dict):
        args = dict(args)
        cr_id = str(args.pop("cr_id", ""))
        try:
            rt = _runtime(cr_id, request)
        except HTTPException as exc:
            return {"error": exc.detail}
        return registry.call(rt, name, args)

    return mcp.handle(message, "autocab", registry.mcp_tools(), call) or {}


COMMAND = re.compile(r"^/autocab\s+(CR_[A-Za-z0-9_]+)\s*(.*)$", re.S)


@router.post("/api/channels/netchat/webhook", response_model=NetChatReply)
def netchat_webhook(body: NetChatMessage, request: Request, x_netchat_token: str = Header(default="")):
    """NetChat bot entry point. Disabled (501) until AUTOCAB_NETCHAT_BOT_TOKEN is set; then '/autocab <CR> [question]'
    answers with the overview, or with the chat when a question follows."""
    if not netchat.enabled():
        raise HTTPException(status_code=501, detail=msg("api.cab_capabilities.netchat_not_configured"))
    if x_netchat_token != os.getenv("AUTOCAB_NETCHAT_BOT_TOKEN", ""):
        raise HTTPException(status_code=401, detail="Sai token bot.")
    match = COMMAND.match(body.text.strip())
    if not match:
        return {"text": msg("api.cab_capabilities.netchat_syntax")}
    cr_id, question = match.group(1), match.group(2).strip()
    rt = _runtime(cr_id, request)
    if question:
        return {"text": _guard(chat_service.answer, rt, [{"role": "user", "content": question}])["answer"], "cr_id": cr_id}
    o = _guard(rt.overview)
    q = o["qd1703"]["summary"]
    lines = [msg("api.cab_capabilities.overview_title_line", cr_id=cr_id, title=o['title']), msg("api.cab_capabilities.overview_time_line", window=o['facts']['window']),
             msg("api.cab_capabilities.overview_counts_line", scenarios=o['counts']['scenarios'], units=o['counts']['units'], steps=o['counts']['steps'], nodes=o['counts']['nodes']),
             msg("api.cab_capabilities.overview_qd1703_line", passed=q['pass'], failed=q['fail'], ask=q['ask'])]
    if o["impact"]:
        lines += [msg("api.cab_capabilities.impact_line_prefix_placeholder", message=w["message"]) for w in o["impact"]["warnings"][:3]]
    return {"text": "\n".join(lines), "cr_id": cr_id}


@router.get("/api/impact-map", response_model=ImpactMap)
def get_impact_map(request: Request):
    """All scheduled CRs with their blast radius on the current inventory (DCIM + live NMS/DCIM changes)."""
    common._check_origin(request)
    return impact_map.build(common._cr_repository(request), common._locator())


@router.post("/api/impact-map/simulate", response_model=LiveEvent)
def simulate_change(body: ImpactSimulation, request: Request):
    """Demo: simulate a DCIM/NMS change (device down/up, device added, reset)."""
    common._check_post_origin(request)
    try:
        return impact_map.simulate(body.action, body.device)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/api/impact-map/stream", response_class=StreamingResponse)
async def impact_map_stream(request: Request, after: int = 0):
    """Server-Sent Events: one 'change' event per inventory change after version `after`; heartbeat every 15 s."""
    common._check_origin(request)

    async def events():
        seen, idle = after, 0
        yield "retry: 3000\n\n"
        while not await request.is_disconnected():
            fresh = dcim_live.events_since(seen)
            for event in fresh:
                seen = event["version"]
                yield f"event: change\nid: {seen}\ndata: {json.dumps(event, ensure_ascii=False)}\n\n"
            idle = 0 if fresh else idle + 1
            if idle >= 15:
                idle = 0
                yield ": heartbeat\n\n"
            await asyncio.sleep(1)

    return StreamingResponse(events(), media_type="text/event-stream", headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})
