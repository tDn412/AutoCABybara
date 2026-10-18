"""CRContext: the GNOC record, MOP scenarios split into review units, Guide fields and tests of one CR.

Built from app/cr/detail.parsed_source (cached per revision), so it never parses Office files itself. Every unit
and step keeps its source reference (MOP sheet!cell) so capabilities and the chat can cite it. Read-only.
"""
from __future__ import annotations

from collections import Counter, OrderedDict

from app.cr import detail as cr_detail
from app.mop.command_risk import classify

PRECHECK, POSTCHECK = "Check trước", "Check sau"
UNASSIGNED = "Chưa xác định đầu việc"
PHASES = ("before", "change", "after", "rollback", "unknown")


def _unit(uid: str, name: str, kind: str, scenario: dict) -> dict:
    return {"id": uid, "name": name, "kind": kind, "scenario": scenario["index"], "scenario_name": scenario["name"],
            "nodes": [], "steps": [], "phases": Counter()}


def split_units(scenarios: list[dict], mops: list[dict]) -> list[dict]:
    """Review units: each MOP task; the shared pre/post checks; steps with no task are grouped per node."""
    units: "OrderedDict[str, dict]" = OrderedDict()
    for scenario, mop in zip(scenarios, mops):
        for step in mop.get("steps", []):
            name = step.get("task_name") or UNASSIGNED
            if name == PRECHECK:
                key, kind, label = f"{scenario['index']}:pre", "PRECHECK", "Kiểm tra trước tác động"
            elif name == POSTCHECK:
                key, kind, label = f"{scenario['index']}:post", "POSTCHECK", "Kiểm tra sau tác động"
            elif name == UNASSIGNED:
                node = step.get("node") or "?"
                key, kind, label = f"{scenario['index']}:node:{node}", "NODE_GROUP", f"Tác động trên {node} (MOP chưa chia đầu việc)"
            else:
                key, kind, label = f"{scenario['index']}:{step.get('task_uid') or name}", "TASK", name
            unit = units.setdefault(key, _unit(key, label, kind, scenario))
            unit["steps"].append(step)
            unit["phases"][step.get("phase") or "unknown"] += 1
            if step.get("node") and step["node"] not in unit["nodes"]:
                unit["nodes"].append(step["node"])
    out = []
    for index, unit in enumerate(units.values(), 1):
        unit["phases"] = {p: unit["phases"].get(p, 0) for p in PHASES}
        unit["number"] = index
        out.append(unit)
    return out


def build(cr: dict, locator) -> dict:
    source = cr_detail.parsed_source(cr, locator)
    mops = source["mops"]
    scenarios = [{"index": i, "name": m.get("mop_code") or m.get("filename"), "filename": m.get("filename"),
                  "artifact_uid": m.get("artifact_uid"), "steps": len(m.get("steps", [])), "nodes": len(m.get("nodes", [])),
                  "tasks": len(m.get("tasks", []))} for i, m in enumerate(mops, 1)]
    units = split_units(scenarios, mops)
    gnoc = source.get("gnoc") or {}
    steps = [s for m in mops for s in m.get("steps", [])]
    risk = Counter(classify(s["command"]) for s in steps if s.get("command") and s.get("phase") == "change")
    guides = [{"filename": g.get("filename"), "artifact_uid": g.get("artifact_uid"),
               "fields": {f["label"]: f["value"] for f in g.get("guide_fields", []) if f.get("value")},
               "sources": {f["label"]: f.get("source_refs", []) for f in g.get("guide_fields", [])}} for g in source.get("guides", [])]
    tests = [{"filename": t.get("filename"), "cases": len(t.get("cases", []))} for t in source.get("tests", [])]
    return {
        "cr_id": cr["id"], "title": gnoc.get("title") or cr.get("title", ""), "gnoc": gnoc, "snapshot": source["snapshot"],
        "source_revision": source["source_revision"], "mops": mops, "scenarios": scenarios, "units": units,
        "nodes": source["mop"].get("nodes", []), "guides": guides, "tests": tests,
        "attachments": source.get("attachments", []), "mop_findings": source["mop"].get("findings", []),
        "counts": {"scenarios": len(mops), "tasks": sum(len(m.get("tasks", [])) for m in mops), "units": len(units),
                   "steps": len(steps), "nodes": len(source["mop"].get("nodes", [])),
                   "phases": dict(Counter(s.get("phase") or "unknown" for s in steps)), "change_commands": dict(risk)},
    }
