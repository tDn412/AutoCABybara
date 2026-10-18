"""CR overview: counts, tasks, the QĐ 1703 criteria and cross-checks between GNOC, MOP and Guide.

Deterministic and fast (no LLM): the QĐ 1703 groups are evaluated on the facts the CR already has (GNOC record,
MOP, DCIM inventory facts, values the BO confirmed), so the overview is current even before AutoCAB runs.
"""
from __future__ import annotations

import re

from app.advisor.cab_adapter import evaluate_confirmed_fields
from app.compat.bo_canonical import source_fields

QD1703_LABELS = {
    "TIME_SEQUENCE": "Tiến trình thời gian T0–T3", "DAYTIME": "Giới hạn tác động ban ngày", "DOMAIN_WINDOW": "Khung giờ theo mảng",
    "BILLING": "Ngày chặn cắt cước", "CONCURRENCY": "Tỷ lệ tác động đồng thời", "HA": "Cặp dự phòng Active/Standby",
    "PILOT": "Thử nghiệm lần đầu & quy mô", "ROLLBACK": "SLA rollback", "SAFEGUARDS": "Kiểm soát cốt lõi (Mục 9–13)",
    "OCS_CHECKLIST": "Checklist OCS Mục 6.1",
}
STATUS_LABEL = {"PASS": "Đạt", "FAIL": "Vi phạm", "NOT_EVALUABLE": "Cần BO trả lời", "NOT_APPLICABLE": "Không áp dụng"}
GUIDE_STEP = re.compile(r"^\s*(B\s*\d+|Bước\s*\d+)", re.I | re.M)


def qd1703(ctx: dict, review_fields: dict, inventory_fields: dict) -> dict:
    fields = {**source_fields(ctx["snapshot"]), **inventory_fields, **review_fields}
    result = evaluate_confirmed_fields(fields)
    groups = []
    for group in result["groups"]:
        groups.append({
            "group": group["group"], "label": QD1703_LABELS.get(group["group"], group["group"]), "status": group["status"],
            "status_label": STATUS_LABEL.get(group["status"], group["status"]),
            "violations": [{"rule_id": v["rule_id"], "message": v["message"], "evidence": v.get("evidence", ""),
                            "ref": v.get("regulatory_ref", ""), "severity": v.get("severity")} for v in group["violations"]],
            "passed": group["passed_rules"], "questions": group["questions"], "recommendations": group["recommendations"],
            "auto_fields": group["auto_fields"], "evidence_refs": group["evidence_refs"][:10],
        })
    applicable = [g for g in groups if g["status"] != "NOT_APPLICABLE"]
    return {"source": "QĐ 1703 (bộ luật CAB đã số hoá)", "groups": groups,
            "summary": {"pass": sum(g["status"] == "PASS" for g in applicable), "fail": sum(g["status"] == "FAIL" for g in applicable),
                        "ask": sum(g["status"] == "NOT_EVALUABLE" for g in applicable), "applicable": len(applicable)}}


def cross_checks(ctx: dict) -> list[dict]:
    out = []

    def add(code, severity, message):
        out.append({"code": code, "severity": severity, "message": message})

    gnoc_nodes = ctx["gnoc"].get("nodes") or []
    mop_nodes = ctx["nodes"]
    mop_names, mop_ips = {n["name"] for n in mop_nodes}, {n.get("ip") for n in mop_nodes if n.get("ip")}
    gnoc_names, gnoc_ips = {n["name"] for n in gnoc_nodes}, {n.get("ip") for n in gnoc_nodes if n.get("ip")}
    if gnoc_nodes:
        only_gnoc = [n["name"] for n in gnoc_nodes if n["name"] not in mop_names and n.get("ip") not in mop_ips]
        only_mop = [n["name"] for n in mop_nodes if n["name"] not in gnoc_names and n.get("ip") not in gnoc_ips]
        if only_gnoc:
            add("GNOC_NODE_NOT_IN_MOP", "MEDIUM", f"{len(only_gnoc)} node khai báo trên GNOC nhưng không có trong MOP: {', '.join(only_gnoc[:5])}.")
        if only_mop:
            add("MOP_NODE_NOT_IN_GNOC", "MEDIUM", f"{len(only_mop)} node trong MOP chưa khai báo trên GNOC: {', '.join(only_mop[:5])}.")
        if not only_gnoc and not only_mop:
            add("NODES_CONSISTENT", "OK", f"Danh sách {len(gnoc_nodes)} node trên GNOC khớp MOP.")
    roles = {a.get("role") for a in ctx["attachments"]}
    missing = [label for role, label in (("mop", "MOP"), ("guide", "Guide"), ("test", "Form test/Checklist")) if role not in roles]
    if missing:
        add("MISSING_ATTACHMENT", "MEDIUM", "Hồ sơ thiếu: " + ", ".join(missing) + ".")
    else:
        add("ATTACHMENTS_COMPLETE", "OK", "Đủ MOP, Guide và file test.")
    guide_steps = next((g["fields"].get("Các bước thực hiện", "") for g in ctx["guides"] if g["fields"]), "")
    tasks = [u for u in ctx["units"] if u["kind"] == "TASK"]
    n_guide = len(GUIDE_STEP.findall(guide_steps))
    if n_guide and tasks and n_guide != len(tasks):
        add("GUIDE_TASK_COUNT", "LOW", f"Guide liệt kê {n_guide} bước, MOP có {len(tasks)} đầu việc; kiểm tra hai tài liệu có cùng phạm vi.")
    if ctx["counts"]["tasks"] == 0 and ctx["counts"]["steps"]:
        add("NO_TASKS", "MEDIUM", "MOP không chia đầu việc; rà soát kịch bản đang nhóm các bước theo node.")
    return out


def build(ctx: dict, review_fields: dict, blast: dict | None) -> dict:
    units = [{"id": u["id"], "number": u["number"], "name": u["name"], "kind": u["kind"], "scenario": u["scenario"],
              "scenario_name": u["scenario_name"], "nodes": len(u["nodes"]), "phases": u["phases"]} for u in ctx["units"]]
    gnoc = ctx["gnoc"]
    return {
        "cr_id": ctx["cr_id"], "title": ctx["title"],
        "facts": {"window": f"{gnoc.get('start_at', '')} – {gnoc.get('end_at', '')}".strip(" –"), "impact": gnoc.get("impact", ""),
                  "service_impact": gnoc.get("service_impact", ""), "executor": gnoc.get("executor", ""), "process": gnoc.get("process", "")},
        "counts": ctx["counts"], "scenarios": ctx["scenarios"], "units": units,
        "qd1703": qd1703(ctx, review_fields, (blast or {}).get("rule_fields", {})),
        "cross_checks": cross_checks(ctx),
        "impact": {"summary": blast["summary"], "warnings": blast["warnings"][:6], "source": blast["source"]} if blast else None,
    }
