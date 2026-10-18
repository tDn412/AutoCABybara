"""Catalogue of capabilities. Each entry is written once and exposed three ways: REST (CAB Studio), tools for the
chat (OpenAI function format) and tools of the AutoCAB MCP endpoint (for other systems, e.g. a NetChat bot later).
Handlers return compact JSON meant to be read by a model or another system, with source refs kept."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Callable

from app.capabilities.runtime import CRRuntime
from app.connectors import vipa
from app.knowledge import index as knowledge


@dataclass(frozen=True)
class Capability:
    name: str
    title: str
    description: str
    parameters: dict
    handler: Callable[[CRRuntime, dict], Any]
    source: str = "AutoCAB"


def _overview(rt: CRRuntime, _args: dict) -> dict:
    o = rt.overview()
    return {"cite_as": "[AutoCAB]", "cr_id": o["cr_id"], "title": o["title"], "facts": o["facts"], "counts": o["counts"],
            "scenarios": [{"index": s["index"], "name": s["name"], "steps": s["steps"]} for s in o["scenarios"]],
            "units": [{"number": u["number"], "name": u["name"], "kind": u["kind"], "phases": u["phases"]} for u in o["units"]][:40],
            "qd1703": [{"group": g["label"], "status": g["status_label"], "violations": [v["message"] for v in g["violations"]],
                        "questions": g["questions"]} for g in o["qd1703"]["groups"]],
            "cross_checks": [c["message"] for c in o["cross_checks"]]}


def _blast(rt: CRRuntime, _args: dict) -> dict:
    b = rt.blast
    if not b:
        return {"error": "Chưa có nguồn inventory DCIM/NIMS."}
    return {"cite_as": "[DCIM]", "source": b["source"], "summary": b["summary"], "warnings": [w["message"] for w in b["warnings"]][:10],
            "nodes": [{"node": n["node"], "dcim": n["asset_id"], "resolution": n["resolution"], "effect": n["effect"],
                       "redundancy": n["redundancy"], "evidence": [x["source"] for x in n["basis"]]} for n in b["nodes"]][:25],
            "affected": [{"name": d["name"], "kind": d["kind"], "impact": d["impact"], "customers": d.get("customers"), "depth": d["depth"]}
                         for d in b["downstream"]][:20],
            "protected_by_redundancy": [p["name"] for p in b["protected"]],
            "conflicts": [{"cr": c["cr_id"], "from": c["start_at"], "to": c["end_at"]} for c in (b["coordination"] or {}).get("conflicts", [])]}


def _review(rt: CRRuntime, args: dict) -> dict:
    r = rt.scenario_review()
    wanted = args.get("unit_number")
    units = [u for u in r["units"] if not wanted or u["number"] == int(wanted)]
    return {"cite_as": "[AutoCAB] hoặc ô nguồn trong refs", "summary": r["summary"], "units": [{
        "number": u["number"], "name": u["name"], "verdict": u["verdict"], "nodes": u["nodes"][:10],
        "code_findings": [{"severity": f["severity"], "message": f["message"], "refs": f["refs"][:3]} for f in u["code_findings"]][:8],
        "ai": ({"summary": u["llm"].get("summary"), "issues": [{k: i.get(k) for k in ("type", "severity", "source", "quote", "problem", "suggestion")}
                                                               for i in u["llm"].get("issues", [])]} if u["llm"].get("status") == "COMPLETE" else u["llm"].get("status"))}
        for u in units][:30]}


def _search(rt: CRRuntime, args: dict) -> dict:
    scope = args.get("scope", "all")
    kinds = {"cr": {"GNOC", "MOP", "GUIDE"}, "policy": {"POLICY"}}.get(scope)
    hits = knowledge.for_cr(rt.ctx).search(str(args.get("query", "")), k=int(args.get("k", 6)), kinds=kinds)
    return {"cite_as": "ref của từng đoạn", "passages": [{"ref": h["ref"], "title": h["title"], "text": h["text"][:1100]} for h in hits]}


def _steps(rt: CRRuntime, args: dict) -> dict:
    unit = next((u for u in rt.ctx["units"] if u["number"] == int(args.get("unit_number", 0))), None)
    if unit is None:
        return {"error": "Không có đầu việc với số thứ tự này; xem danh sách trong get_cr_overview."}
    steps = [s for s in unit["steps"] if (not args.get("phase") or s.get("phase") == args["phase"])
             and (not args.get("node") or s.get("node") == args["node"])]
    return {"cite_as": "ref của từng bước, ví dụ [Execute!E42]", "unit": unit["name"], "total": len(steps), "steps": [
        {"ref": s.get("source"), "phase": s.get("phase"), "node": s.get("node"), "command": str(s.get("command") or "")[:200],
         "expected": str(s.get("expected") or "")[:160]} for s in steps[:40]]}


CR_ARG = {"type": "object", "properties": {}}
CAPABILITIES: list[Capability] = [
    Capability("get_cr_overview", "Tổng quan CR", "Tổng quan CR: thông tin GNOC, số kịch bản/đầu việc/bước, danh sách đầu việc, "
               "kết quả 10 nhóm tiêu chí QĐ 1703 và đối chiếu GNOC–MOP–Guide.", CR_ARG, _overview),
    Capability("get_blast_radius", "Ảnh hưởng mạng", "Ảnh hưởng trên tô-pô DCIM/NIMS: node tác động, loại tác động suy ra từ lệnh, dịch vụ/khách hàng "
               "bị ảnh hưởng, cặp dự phòng, SPOF và CR trùng lịch.", CR_ARG, _blast),
    Capability("get_scenario_review", "Rà soát kịch bản", "Kết quả rà soát từng đầu việc của MOP (kiểm tra bằng code và nhận định AI nếu đã chạy).",
               {"type": "object", "properties": {"unit_number": {"type": "integer", "description": "Số thứ tự đầu việc; bỏ trống để lấy tất cả"}}}, _review),
    Capability("search_documents", "Tìm trong hồ sơ & QĐ 1703", "Tìm đoạn văn liên quan trong hồ sơ CR (GNOC, MOP, Guide) và QĐ 1703; mỗi đoạn có mã nguồn để trích dẫn.",
               {"type": "object", "properties": {"query": {"type": "string"}, "scope": {"type": "string", "enum": ["all", "cr", "policy"]}},
                "required": ["query"]}, _search),
    Capability("get_mop_steps", "Bước MOP của đầu việc", "Các bước (lệnh, kết quả mong đợi, ô nguồn) của một đầu việc, lọc theo pha hoặc node.",
               {"type": "object", "properties": {"unit_number": {"type": "integer"}, "phase": {"type": "string", "enum": ["before", "change", "after", "rollback"]},
                                                 "node": {"type": "string"}}, "required": ["unit_number"]}, _steps),
]
BY_NAME = {c.name: c for c in CAPABILITIES}


def catalogue() -> list[dict]:
    items = [{"name": c.name, "title": c.title, "description": c.description, "parameters": c.parameters, "source": c.source} for c in CAPABILITIES]
    if vipa.enabled():
        items += [{"name": t["name"], "title": t["name"], "description": t["description"], "parameters": t["inputSchema"], "source": "VIPA (MCP demo)"}
                  for t in vipa.TOOLS]
    return items


def chat_tools() -> list[dict]:
    return [{"type": "function", "function": {"name": i["name"], "description": i["description"], "parameters": i["parameters"]}} for i in catalogue()]


def mcp_tools() -> list[dict]:
    """AutoCAB capabilities as MCP tools; each takes cr_id in addition to its own arguments."""
    return [{"name": c.name, "description": c.description,
             "inputSchema": {**c.parameters, "properties": {"cr_id": {"type": "string"}, **c.parameters.get("properties", {})},
                             "required": ["cr_id", *c.parameters.get("required", [])]}} for c in CAPABILITIES]


def call(rt: CRRuntime, name: str, args: dict) -> Any:
    if name in BY_NAME:
        return BY_NAME[name].handler(rt, args or {})
    if name.startswith("vipa_") and vipa.enabled():
        return rt.vipa.call(name, args or {})
    return {"error": f"Không có công cụ {name}."}
