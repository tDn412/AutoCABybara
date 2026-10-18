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

router = APIRouter(tags=["cab-studio-capabilities"])


def _runtime(cr_id: str, request: Request) -> CRRuntime:
    repo = common._cr_repository(request)
    try:
        cr = repo.get_studio_cr(cr_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail="Không tìm thấy CR.") from exc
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
        raise HTTPException(status_code=409, detail="Chưa có nguồn inventory DCIM/NIMS (AUTOCAB_DCIM_SOURCE=off).")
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
        raise HTTPException(status_code=503, detail="Chưa cấu hình LLM; kết quả kiểm tra bằng code vẫn dùng được.")
    rt = _runtime(cr_id, request)
    jobs = _guard(scenario_review.start_llm, rt.ctx, rt.inventory, rt.review_cache, body.unit_ids, body.refresh)
    if jobs:
        background.add_task(_run_reviews, jobs, rt.review_cache, gateway.settings().model)
    return {**rt.scenario_review(), "started": len(jobs)}


@router.post("/api/crs/{cr_id}/chat", response_model=ChatAnswer)
def chat(cr_id: str, body: ChatRequest, request: Request):
    common._check_post_origin(request)
    if body.messages[-1].role != "user":
        raise HTTPException(status_code=422, detail="Tin nhắn cuối phải là câu hỏi của người dùng.")
    rt = _runtime(cr_id, request)
    _guard(lambda: rt.ctx)
    return chat_service.answer(rt, [m.model_dump() for m in body.messages])


def _workspace_turn(body: ChatRequest, request: Request):
    common._check_post_origin(request)
    if body.messages[-1].role != "user":
        raise HTTPException(status_code=422, detail="Tin nhắn cuối phải là câu hỏi của người dùng.")
    ws = workspace_chat.Workspace(common._cr_repository(request), common._locator())
    return workspace_chat.stream(ws, [m.model_dump() for m in body.messages], date.today().isoformat())


@router.post("/api/chat", response_model=ChatAnswer)
def workspace_chat_answer(body: ChatRequest, request: Request):
    """Chat over all CRs, DCIM and QĐ 1703 (trang Tổng quan)."""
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
        raise HTTPException(status_code=503, detail="VIPA demo đang tắt (AUTOCAB_VIPA_SOURCE=off).")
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
    """NetChat bot entry point. Disabled (501) until AUTOCAB_NETCHAT_BOT_TOKEN is set; then '/autocab <CR> [câu hỏi]'
    answers with the overview, or with the chat when a question follows."""
    if not netchat.enabled():
        raise HTTPException(status_code=501, detail="Kênh NetChat chưa được cấu hình (AUTOCAB_NETCHAT_BOT_TOKEN).")
    if x_netchat_token != os.getenv("AUTOCAB_NETCHAT_BOT_TOKEN", ""):
        raise HTTPException(status_code=401, detail="Sai token bot.")
    match = COMMAND.match(body.text.strip())
    if not match:
        return {"text": "Cú pháp: /autocab <MÃ_CR> [câu hỏi]"}
    cr_id, question = match.group(1), match.group(2).strip()
    rt = _runtime(cr_id, request)
    if question:
        return {"text": _guard(chat_service.answer, rt, [{"role": "user", "content": question}])["answer"], "cr_id": cr_id}
    o = _guard(rt.overview)
    q = o["qd1703"]["summary"]
    lines = [f"{cr_id}: {o['title']}", f"Thời gian: {o['facts']['window']}",
             f"{o['counts']['scenarios']} kịch bản · {o['counts']['units']} đầu việc · {o['counts']['steps']} bước · {o['counts']['nodes']} node",
             f"QĐ 1703: {q['pass']} đạt · {q['fail']} vi phạm · {q['ask']} cần BO trả lời"]
    if o["impact"]:
        lines += ["Ảnh hưởng: " + w["message"] for w in o["impact"]["warnings"][:3]]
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
