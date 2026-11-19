"""CR overview: counts, tasks, the Decision 1703 criteria and cross-checks between GNOC, MOP and Guide.

Deterministic and fast (no LLM): the Decision 1703 groups are evaluated on the facts the CR already has (GNOC
record, MOP, DCIM inventory facts, values the BO confirmed), so the overview is current even before AutoCAB runs.
"""
from __future__ import annotations

import re

from app.advisor.cab_adapter import evaluate_confirmed_fields
from app.compat.bo_canonical import source_fields
from app.text import msg, term

QD1703_LABELS = {
    "TIME_SEQUENCE": msg("capabilities.overview.label_time_sequence"), "DAYTIME": msg("capabilities.overview.label_daytime"),
    "DOMAIN_WINDOW": msg("capabilities.overview.label_domain_window"),
    "BILLING": msg("capabilities.overview.label_billing"), "CONCURRENCY": msg("capabilities.overview.label_concurrency"),
    "HA": msg("capabilities.overview.label_ha"),
    "PILOT": msg("capabilities.overview.label_pilot"), "ROLLBACK": msg("capabilities.overview.label_rollback"),
    "SAFEGUARDS": msg("capabilities.overview.label_safeguards"),
    "OCS_CHECKLIST": msg("capabilities.overview.label_ocs_checklist"),
}
STATUS_LABEL = {"PASS": msg("capabilities.overview.status_pass"), "FAIL": msg("capabilities.overview.status_fail"),
                "NOT_EVALUABLE": msg("capabilities.overview.status_not_evaluable"), "NOT_APPLICABLE": msg("capabilities.overview.status_not_applicable")}
GUIDE_STEP = re.compile(term("capabilities.overview.guide_step_pattern"), re.I | re.M)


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
    return {"source": msg("capabilities.overview.qd1703_source"), "groups": groups,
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
            add("GNOC_NODE_NOT_IN_MOP", "MEDIUM", msg("capabilities.overview.cross_check_gnoc_node_not_in_mop", count=len(only_gnoc), nodes=", ".join(only_gnoc[:5])))
        if only_mop:
            add("MOP_NODE_NOT_IN_GNOC", "MEDIUM", msg("capabilities.overview.cross_check_mop_node_not_in_gnoc", count=len(only_mop), nodes=", ".join(only_mop[:5])))
        if not only_gnoc and not only_mop:
            add("NODES_CONSISTENT", "OK", msg("capabilities.overview.cross_check_nodes_consistent", count=len(gnoc_nodes)))
    roles = {a.get("role") for a in ctx["attachments"]}
    missing = [label for role, label in (("mop", "MOP"), ("guide", "Guide"), ("test", "Form test/Checklist")) if role not in roles]
    if missing:
        add("MISSING_ATTACHMENT", "MEDIUM", msg("capabilities.overview.cross_check_missing_attachment_prefix") + ", ".join(missing) + ".")
    else:
        add("ATTACHMENTS_COMPLETE", "OK", msg("capabilities.overview.cross_check_attachments_complete"))
    guide_steps = next((g["fields"].get(term("capabilities.overview.guide_field_steps"), "") for g in ctx["guides"] if g["fields"]), "")
    tasks = [u for u in ctx["units"] if u["kind"] == "TASK"]
    n_guide = len(GUIDE_STEP.findall(guide_steps))
    if n_guide and tasks and n_guide != len(tasks):
        add("GUIDE_TASK_COUNT", "LOW", msg("capabilities.overview.cross_check_guide_task_count", n_guide=n_guide, tasks=len(tasks)))
    if ctx["counts"]["tasks"] == 0 and ctx["counts"]["steps"]:
        add("NO_TASKS", "MEDIUM", msg("capabilities.overview.cross_check_no_tasks"))
    return out


def build(ctx: dict, review_fields: dict, blast: dict | None) -> dict:
    units = [{"id": u["id"], "number": u["number"], "name": u["name"], "kind": u["kind"], "scenario": u["scenario"],
              "scenario_name": u["scenario_name"], "nodes": len(u["nodes"]), "phases": u["phases"]} for u in ctx["units"]]
    gnoc = ctx["gnoc"]
    return {
        "cr_id": ctx["cr_id"], "title": ctx["title"],
        "facts": {"window": f"{gnoc.get('start_at', '')} \u2013 {gnoc.get('end_at', '')}".strip(" \u2013"), "impact": gnoc.get("impact", ""),
                  "service_impact": gnoc.get("service_impact", ""), "executor": gnoc.get("executor", ""), "process": gnoc.get("process", "")},
        "counts": ctx["counts"], "scenarios": ctx["scenarios"], "units": units,
        "qd1703": qd1703(ctx, review_fields, (blast or {}).get("rule_fields", {})),
        "cross_checks": cross_checks(ctx),
        "impact": {"summary": blast["summary"], "warnings": blast["warnings"][:6], "source": blast["source"]} if blast else None,
    }
