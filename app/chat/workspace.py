"""Workspace chat (Overview): questions across all CRs, the network inventory and QD 1703.

Retrieval is the same BM25 index as the CR chat, built over every CR's passages plus QD 1703; CR passages carry the
CR number in their ref ("603307/GNOC:<desc>/when") so citations stay unambiguous. Per-CR capabilities are exposed with
a cr_id argument and run on a CRRuntime, so answers match the CR screen.
"""
from __future__ import annotations

import re
from collections import OrderedDict

import httpx

from app.capabilities import impact_map, registry
from app.capabilities.runtime import CRRuntime
from app.chat import service
from app.connectors import dcim, vipa
from app.context import cr_context
from app.knowledge import index as knowledge
from app.text import msg, prompt

SYSTEM = prompt("chat_workspace_system")
CR_ID = {"cr_id": {"type": "string", "description": msg("chat.workspace.cr_id_param_description")}}
WORKSPACE_TOOLS = [
    {"name": "list_crs", "description": msg("chat.workspace.tool_list_crs_description"),
     "parameters": {"type": "object", "properties": {"night": {"type": "string"}, "query": {"type": "string"}}}},
    {"name": "find_crs_by_device", "description": msg("chat.workspace.tool_find_crs_by_device_description"),
     "parameters": {"type": "object", "properties": {"device": {"type": "string"}}, "required": ["device"]}},
    {"name": "search_knowledge", "description": msg("chat.workspace.tool_search_knowledge_description"),
     "parameters": {"type": "object", "properties": {"query": {"type": "string"}, "cr_id": {"type": "string"},
                                                     "scope": {"type": "string", "enum": ["all", "cr", "policy"]}}, "required": ["query"]}},
]
_INDEX: "OrderedDict[tuple, knowledge.Index]" = OrderedDict()


def tools() -> list[dict]:
    out = [{"type": "function", "function": t} for t in WORKSPACE_TOOLS]
    for cap in registry.CAPABILITIES:
        if cap.name == "search_documents":
            continue
        params = {**cap.parameters, "properties": {**CR_ID, **cap.parameters.get("properties", {})},
                  "required": ["cr_id", *cap.parameters.get("required", [])]}
        out.append({"type": "function", "function": {"name": cap.name, "description": cap.description, "parameters": params}})
    if vipa.enabled():
        out += [{"type": "function", "function": {"name": t["name"], "description": t["description"], "parameters": t["inputSchema"]}}
                for t in vipa.TOOLS]
    return out


class Workspace:
    def __init__(self, repo, locator):
        self.repo, self.locator = repo, locator
        self.records = [r for r in repo.list_studio_crs() if r.get("origin") == "LOCAL_FOLDER"]
        self._runtimes: dict[str, CRRuntime] = {}
        self._map: dict | None = None
        self.cells: set[str] = set()

    def resolve(self, text: str) -> dict | None:
        text = str(text or "").strip()
        if not text:
            return None
        exact = next((r for r in self.records if r["id"] == text), None)
        if exact:
            return exact
        hits = [r for r in self.records if r["id"].endswith(text) or text in r["id"]]
        return hits[0] if len(hits) == 1 else None

    def runtime(self, record: dict) -> CRRuntime:
        if record["id"] not in self._runtimes:
            self._runtimes[record["id"]] = CRRuntime(record, self.locator, self.repo, self.repo.path)
        return self._runtimes[record["id"]]

    def impact(self) -> dict:
        if self._map is None:
            self._map = impact_map.build(self.repo, self.locator)
        return self._map

    def _crs(self) -> list[dict]:
        data = self.impact()
        names = {d["id"]: d["name"] for d in data.get("devices", [])} | {s["id"]: s["name"] for s in data.get("services", [])}
        return [{"cr_id": c["cr_id"], "title": c["title"], "start_at": c["start_at"], "end_at": c["end_at"], "night": c["night"],
                 "devices": [names.get(d, d) for d in c["touched"]][:12],
                 "affected": [names.get(a, a) for a in c["affected"]][:10], "summary": c["summary"],
                 "warnings": [w["message"] for w in c["warnings"]][:5], "conflicts_with": c["conflicts"],
                 "not_on_dcim": c["not_found"][:5], "_touched": set(c["touched"]), "_ids": set(c["touched"]) | set(c["affected"]) | set(c["protected"])}
                for c in data.get("crs", [])]

    def list_crs(self, args: dict) -> dict:
        night, query = str(args.get("night", "")).strip(), str(args.get("query", "")).strip().lower()
        crs = [c for c in self._crs() if (not night or c["night"] == night) and (not query or query in (c["title"] + c["cr_id"]).lower())]
        known = {c["cr_id"] for c in crs}
        unscheduled = [{"cr_id": r["id"], "title": r.get("title", ""), "note": msg("chat.workspace.note_unscheduled")}
                       for r in self.records if r["id"] not in known and not night
                       and (not query or query in (r.get("title", "") + r["id"]).lower())]
        return {"cite_as": "[AutoCAB]", "nights": sorted({c["night"] for c in self._crs()}), "total": len(crs),
                "crs": [{k: v for k, v in c.items() if not k.startswith("_")} for c in crs], "other_crs": unscheduled}

    def find_by_device(self, args: dict) -> dict:
        inv = dcim.inventory()
        if inv is None:
            return {"error": msg("chat.workspace.no_dcim_source")}
        query = str(args.get("device", "")).strip()
        resolved = inv.resolve(query)
        ids = {resolved["id"]} if resolved.get("id") else {
            i for i, item in {**inv.devices, **inv.services}.items() if query.lower() in (item.get("name", "") + i).lower()}
        if not ids:
            return {"error": msg("chat.workspace.not_on_dcim", query=query)}
        hits = []
        for c in self._crs():
            touched = c["_ids"] & ids
            if touched:
                hits.append({"cr_id": c["cr_id"], "title": c["title"], "start_at": c["start_at"], "end_at": c["end_at"],
                             "relation": msg("chat.workspace.relation_direct") if touched & c["_touched"] else msg("chat.workspace.relation_indirect"), "matched": sorted(touched),
                             "summary": c["summary"], "warnings": c["warnings"], "conflicts_with": c["conflicts_with"]})
        return {"cite_as": "[AutoCAB]", "matched_assets": sorted(ids)[:10], "crs": hits}

    def index(self) -> knowledge.Index:
        contexts = []
        for record in self.records:
            try:
                contexts.append(self.runtime(record).ctx)
            except (ValueError, KeyError, OSError):
                continue
        key = tuple((c["cr_id"], c["source_revision"]) for c in contexts)
        if key not in _INDEX:
            passages = []
            for ctx in contexts:
                short = m.group() if (m := re.search(r"\d{6}$", ctx["cr_id"])) else ctx["cr_id"]
                passages += [{**p, "ref": f"{short}/{p['ref']}", "title": f"{ctx['cr_id']} \u00b7 {p['title']}", "cr_id": ctx["cr_id"]}
                             for p in knowledge.cr_passages(ctx)]
            _INDEX[key] = knowledge.Index(passages + knowledge.policy_passages())
            while len(_INDEX) > 2:
                _INDEX.popitem(last=False)
        for ctx in contexts:
            self.cells |= {s.get("source") for u in ctx["units"] for s in u["steps"] if s.get("source")}
        return _INDEX[key]

    def search(self, args: dict) -> dict:
        record = self.resolve(args.get("cr_id", "")) if args.get("cr_id") else None
        if args.get("cr_id") and record is None:
            return {"error": msg("chat.workspace.cr_not_resolved_id", cr_id=args['cr_id'])}
        kinds = {"cr": {"GNOC", "MOP", "GUIDE"}, "policy": {"POLICY"}}.get(args.get("scope", "all"))
        hits = self.index().search(str(args.get("query", "")), k=40 if record else int(args.get("k", 8)), kinds=kinds)
        if record:
            hits = [h for h in hits if h.get("cr_id") in (None, record["id"])][:8]
        return {"cite_as": msg("chat.workspace.cite_as_passage_ref"), "passages": [{"ref": h["ref"], "title": h["title"], "text": h["text"][:900]} for h in hits]}

    def call(self, name: str, args: dict):
        args = dict(args or {})
        if name == "list_crs":
            return self.list_crs(args)
        if name == "find_crs_by_device":
            return self.find_by_device(args)
        if name == "search_knowledge":
            return self.search(args)
        if name.startswith("vipa_"):
            return vipa.VipaMock(dcim.inventory()).call(name, args) if vipa.enabled() else {"error": msg("chat.workspace.vipa_disabled")}
        if name not in registry.BY_NAME:
            return {"error": msg("chat.workspace.no_such_tool", name=name)}
        record = self.resolve(args.pop("cr_id", ""))
        if record is None:
            return {"error": msg("chat.workspace.cr_not_resolved")}
        try:
            rt = self.runtime(record)
            self.cells |= {s.get("source") for u in rt.ctx["units"] for s in u["steps"] if s.get("source")}
            return {"cr_id": record["id"], **registry.call(rt, name, args)}
        except (ValueError, KeyError, OSError) as error:
            return {"error": msg("chat.workspace.record_read_failed", id=record['id'], error=error)}


def stream(ws: Workspace, history: list[dict], today: str, *, client: httpx.Client | None = None):
    crs = ", ".join(f"{r['id']} ({r.get('title', '')[:60]})" for r in ws.records[:30])
    system = SYSTEM.format(today=today, count=len(ws.records), crs=crs)
    yield from service.run(system, history, tools(), ws.call, ws.cells, client=client)
