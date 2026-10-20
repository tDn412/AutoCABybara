"""The five evaluation steps of one CR and the conclusion shown to the BO.

Every finding of the job belongs to one step (Hồ sơ, Kịch bản MOP, Ảnh hưởng & lịch, QĐ 1703, Rà soát AI). Findings with
the same cause are merged into one problem (e.g. the QĐ 1703 one-node rule and the "both nodes of the pair disrupted"
impact warning are the same HA pair). The conclusion is a suggestion for the BO, never a CAB decision:
  - a blocking problem found by code on real data          -> suggest returning the CR
  - blocking only on demo data, open questions, or a code step that could not run -> the BO must confirm
  - otherwise                                               -> suggest approving
LLM findings are never blocking. The CAB chair level follows QĐ 1703 Điều 5 mục 2 from the DCIM role of each node.
"""
from __future__ import annotations

import re
from collections import defaultdict

STEPS = (
    ("DOCS", "Hồ sơ", "code"),
    ("MOP", "Kịch bản MOP", "code"),
    ("IMPACT", "Ảnh hưởng & lịch", "code"),
    ("RULES", "QĐ 1703", "code"),
    ("AI", "Rà soát AI", "llm"),
)
STAGE_STEP = {"DOCS": "DOCS", "LINT": "MOP", "LLM": "MOP", "IMPACT": "IMPACT", "COORDINATION": "IMPACT",
              "CAB_RULES": "RULES", "UNIT_REVIEW": "AI", "AI_REVIEW": "AI"}
BLOCK = {"BLOCKING", "CRITICAL", "ERROR", "HIGH"}
WARN = {"WARNING", "MEDIUM", "MAJOR"}
LEVEL_ORDER = {"BLOCK": 0, "WARN": 1, "INFO": 2}
# notes about how a step was read, not about the CR
NOTES = {"ACTION_RULE_INFERRED", "LLM_STEP_ANNOTATION"}
# the HA pair seen by the QĐ 1703 rule, by the impact analysis and by the LLM: one problem
HA_CODES = {"RULE-GEN-01-PAIR", "IMPACT_HA_BOTH_DISRUPTED", "IMPACT_HA_BOTH_CONFIGURED"}
HINTS = {
    "RETURN": "Đề xuất trả CR",
    "CONFIRM": "Cần BO xác nhận",
    "APPROVE": "Đề xuất duyệt",
}
# QĐ 1703 Điều 5 mục 2: who chairs the CAB, by the kind of network element touched
CHAIR_LEVELS = (
    ("BAN_TGD", "Ban Tổng Giám đốc TCT chủ trì", {"POP_ROUTER", "IGW", "RR", "ROUTE_REFLECTOR", "P", "CORE_ROUTER"},
     "thiết bị IP core lớp P, IGW, POP, RR"),
    ("BAN_GD_TT", "Ban Giám đốc Trung tâm chủ trì", {"PE", "AGG", "CT", "BRAS", "FIREWALL", "CGNAT", "DNS"},
     "thiết bị IP từ AGG, CT, PE, BRAS, DNS, firewall, CGNAT"),
)
CHAIR_REF = "QĐ 1703 Điều 5 mục 2"
_NODE_PREFIX = re.compile(r"^([A-Za-z0-9][A-Za-z0-9._-]{3,}):\s")


def step_of(finding: dict) -> str:
    origin, code = finding.get("origin"), str(finding.get("code", ""))
    if origin == "AUTOCAB_AI":
        return "AI"
    if origin == "AUTOCAB_DOCS":
        return "DOCS"
    if origin == "AUTOCAB_CAB":
        return "IMPACT" if code.startswith("IMPACT_") or code == "SCHEDULE_OVERLAP" else "RULES"
    return "MOP"


def level_of(finding: dict) -> str:
    severity = str(finding.get("severity", "")).upper()
    level = "BLOCK" if severity in BLOCK else "WARN" if severity in WARN else "INFO"
    # the LLM can raise attention, never block
    return "WARN" if level == "BLOCK" and finding.get("origin") == "AUTOCAB_AI" else level


def _node(finding: dict, step_nodes: dict[str, str]) -> str | None:
    if finding.get("step_uid") and step_nodes.get(finding["step_uid"]):
        return step_nodes[finding["step_uid"]]
    match = _NODE_PREFIX.match(str(finding.get("title", "")))
    return match.group(1) if match else None


def root_cause(finding: dict, step_nodes: dict[str, str]) -> str:
    code = str(finding.get("code", ""))
    if code in HA_CODES:
        return "HA_PAIR"
    if code == "SCHEDULE_OVERLAP":
        return "OVERLAP:" + str(finding.get("id", "")).split(":", 1)[-1]
    return f"{code}|{_node(finding, step_nodes) or '-'}"


def _demo(finding: dict, demo_inventory: bool, demo_schedule: bool) -> bool:
    refs = finding.get("evidence_refs") or []
    return (demo_inventory and any(str(r).startswith("DCIM:") for r in refs)) or \
        (demo_schedule and finding.get("code") == "SCHEDULE_OVERLAP")


def problems_of(findings: list[dict], step_nodes: dict[str, str], demo_inventory: bool, demo_schedule: bool) -> list[dict]:
    groups: dict[str, list[dict]] = defaultdict(list)
    for finding in findings:
        if finding.get("code") in NOTES or level_of(finding) == "INFO":
            continue
        groups[root_cause(finding, step_nodes)].append(finding)
    # the same check on several nodes is one problem listing the nodes (CR 531861: 35 nodes x 2 checks were 70 lines)
    merged: dict[str, list[dict]] = defaultdict(list)
    for key, items in groups.items():
        merged[key.split("|", 1)[0]].extend(items)
    out = []
    for key, items in merged.items():
        items.sort(key=lambda f: (LEVEL_ORDER[level_of(f)], f.get("origin") == "AUTOCAB_AI"))
        first = items[0]
        blocking = [f for f in items if level_of(f) == "BLOCK"]
        title = "Tác động cả hai node của cặp dự phòng" if key == "HA_PAIR" else first.get("title", "")
        out.append({
            "key": key, "title": title[:200], "detail": str(first.get("detail", ""))[:400],
            "level": "BLOCK" if blocking else "WARN",
            "steps": sorted({step_of(f) for f in items}, key=[s[0] for s in STEPS].index),
            "count": len(items), "codes": sorted({str(f.get("code")) for f in items}),
            "sources": sorted({"AI" if f.get("origin") == "AUTOCAB_AI" else "CODE" for f in items}),
            # demo only when every blocking finding rests on demo data
            "demo_data": bool(blocking) and all(_demo(f, demo_inventory, demo_schedule) for f in blocking),
            "node": _node(first, step_nodes) if key != "HA_PAIR" else None,
            "nodes": sorted({n for f in items if (n := _node(f, step_nodes))})[:20],
            "finding_ids": [f.get("id") for f in items][:20],
            "evidence_refs": list(dict.fromkeys(r for f in items for r in (f.get("evidence_refs") or [])))[:8],
        })
    out.sort(key=lambda p: (LEVEL_ORDER[p["level"]], p["demo_data"], p["sources"] == ["AI"], -p["count"]))
    return out


def chair_level(blast: dict, inventory) -> dict:
    """CAB chair suggested from the DCIM role of the nodes the CR changes (QĐ 1703 Điều 5 mục 2)."""
    roles, unresolved = {}, []
    for row in (blast or {}).get("nodes", []):
        if not row.get("change_steps"):
            continue
        asset = inventory.asset(row["asset_id"]) if inventory is not None and row.get("asset_id") else {}
        if asset.get("role"):
            roles[row["node"]] = str(asset["role"]).upper()
        else:
            unresolved.append(row["node"])
    if unresolved and not roles:
        return {"level": "UNKNOWN", "label": "Chưa xác định cấp chủ trì", "basis": [], "ref": CHAIR_REF,
                "scope": "không node nào của CR có trên DCIM", "unresolved_nodes": unresolved[:10]}
    for level, label, members, scope in CHAIR_LEVELS:
        basis = sorted(f"{node} ({role})" for node, role in roles.items() if role in members)
        if basis:
            return {"level": level, "label": label, "basis": basis[:10], "scope": scope, "ref": CHAIR_REF, "unresolved_nodes": unresolved[:10]}
    return {"level": "LANH_DAO_PHONG", "label": "Lãnh đạo Phòng BO chủ trì", "basis": [], "ref": CHAIR_REF,
            "scope": "không có node thuộc nhóm phải mời Ban Giám đốc", "unresolved_nodes": unresolved[:10]}


def build(findings: list[dict], stages: list[dict], cab_evaluation: dict, blast: dict, coordination: dict,
          scripts: list[dict], inventory=None) -> dict:
    step_nodes = {s.get("uid"): s.get("node") for script in scripts for s in script.get("steps", []) if s.get("uid")}
    demo_inventory = "demo" in str((blast or {}).get("source", "")).lower()
    demo_schedule = "demo" in str((coordination or {}).get("source", "")).lower()
    problems = problems_of(findings, step_nodes, demo_inventory, demo_schedule)

    steps = []
    by_stage = {s["stage"]: s for s in stages}
    for step_id, title, kind in STEPS:
        mine = [by_stage[name] for name, owner in STAGE_STEP.items() if owner == step_id and name in by_stage]
        statuses = {s["status"] for s in mine}
        if not mine or statuses <= {"DISABLED"}:
            coverage = "NOT_RUN"
        elif statuses <= {"COMPLETE"}:
            coverage = "FULL"
        elif statuses & {"COMPLETE", "PARTIAL"}:
            coverage = "PARTIAL"
        else:
            coverage = "NONE"
        own = [f for f in findings if step_of(f) == step_id and f.get("code") not in NOTES]
        counts = {"block": sum(level_of(f) == "BLOCK" for f in own), "warn": sum(level_of(f) == "WARN" for f in own),
                  "info": sum(level_of(f) == "INFO" for f in own)}
        steps.append({
            "id": step_id, "title": title, "kind": kind,
            "coverage": {"status": coverage, "reasons": [r for s in mine for r in s.get("reasons", [])][:6],
                         "demo_data": (step_id == "IMPACT" and (demo_inventory or demo_schedule))
                         or any(p["demo_data"] for p in problems if step_id in p["steps"])},
            "counts": counts,
            "problems": [p["key"] for p in problems if step_id in p["steps"]],
        })

    questions = [{"step": "RULES", "text": f"{g['group']}: {q}"} for g in (cab_evaluation or {}).get("groups", []) for q in g.get("questions", [])]
    # a code check that could not run is a question for the BO, even when the other checks of its step ran
    titles = {step_id: title for step_id, title, _ in STEPS}
    for name, owner in STAGE_STEP.items():
        stage = by_stage.get(name)
        if stage and owner != "AI" and stage["status"] in ("NOT_EVALUABLE", "FAILED"):
            questions.append({"step": owner, "text": f"Bước {titles[owner]} chưa chạy được một phần ({name}): "
                              + ("; ".join(stage.get("reasons", [])[:2]) or "không rõ lý do")})
    # the AI step never changes the suggestion, but the BO must know when it did not run
    ai_step = next(step for step in steps if step["id"] == "AI")
    notes = [] if ai_step["coverage"]["status"] in ("FULL", "NOT_RUN") else \
        [f"Rà soát AI {'không chạy được' if ai_step['coverage']['status'] == 'NONE' else 'chỉ chạy được một phần'}: "
         + ("; ".join(ai_step["coverage"]["reasons"][:2]) or "không rõ lý do")]
    real_block = [p for p in problems if p["level"] == "BLOCK" and not p["demo_data"]]
    demo_block = [p for p in problems if p["level"] == "BLOCK" and p["demo_data"]]
    if real_block:
        hint, reasons = "RETURN", [p["title"] for p in real_block[:5]]
    elif demo_block or questions:
        hint = "CONFIRM"
        reasons = [p["title"] + " (dữ liệu giả lập, cần xác minh)" for p in demo_block[:5]] + [q["text"] for q in questions[:5]]
    else:
        hint, reasons = "APPROVE", ["Không có vấn đề chặn từ kiểm tra bằng code."]
    return {
        "version": 1,
        "steps": steps,
        "problems": problems,
        "conclusion": {
            "hint": hint, "label": HINTS[hint], "reasons": reasons, "questions": questions[:20], "notes": notes,
            "chair": chair_level(blast, inventory),
            "counts": {"block": len(real_block) + len(demo_block), "warn": sum(p["level"] == "WARN" for p in problems),
                       "ai_only": sum(p["sources"] == ["AI"] for p in problems), "questions": len(questions)},
            "scope": "Gợi ý hỗ trợ BO; không phải quyết định phê duyệt CAB. Nhận định AI không bao giờ làm CR bị đề xuất trả.",
        },
    }
