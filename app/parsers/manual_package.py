"""One deterministic document pipeline for folder BO and uploaded CR packages."""
from __future__ import annotations

import hashlib
from pathlib import Path

from app.parsers.manual_contract import (
    VERSION, PARSER_VERSION, TemplateError, known, normalize, parse_guide,
    parse_tables, text, value_state, workbook, mop_version,
)
from app.text import msg


def issue(code, source, detail, severity="MEDIUM"):
    return {"code": code, "source": source, "detail": detail, "severity": severity}


def mop_sections(content):
    """Preserve all populated source cells, including supporting sheets and formulas.

    Row dictionaries retain actual header names; commands themselves use bo_parser.
    No workbook formula is evaluated or interpreted as a confirmed value.
    """
    from app.compat.bo_parser import canonical_sheet_key
    sections = []
    with workbook(content) as book:
        for sheet in book:
            key = canonical_sheet_key(sheet.title)
            role = "INDEX" if key == "mop" else "STEPS" if key in {"execute", "check before change", "check after change"} else "DATA"
            rows = []
            for row in sheet:
                cells = [{"value": text(c.value), "state": value_state(c.value), "source": f"{sheet.title}!{c.coordinate}"}
                         for c in row if c.value is not None]
                if cells:
                    rows.append({"row": row[0].row, "cells": cells})
            header = next((row for row in sheet.iter_rows(max_row=min(sheet.max_row, 12))
                           if any(normalize(c.value) in {"stt", "tt", "ma mop"} for c in row)), None)
            records = []
            if role == "DATA" and header:
                columns = {c.column: text(c.value) for c in header if c.value is not None}
                for row in sheet.iter_rows(min_row=header[0].row + 1):
                    fields = [{"field": label, "value": text(sheet.cell(row[0].row, col).value),
                               "state": value_state(sheet.cell(row[0].row, col).value),
                               "source": f"{sheet.title}!{sheet.cell(row[0].row, col).coordinate}"} for col, label in columns.items()]
                    if any(f["value"] for f in fields):
                        records.append(fields)
            sections.append({"sheet": sheet.title, "role": role, "rows": rows, "records": records})
    return sections


def kpi_records(document):
    result = []
    for section in document.get("sections", []):
        if "kpi" not in normalize(section["sheet"]):
            continue
        for record in section["records"]:
            fields = {normalize(f["field"]): f for f in record}
            metric = fields.get("noi dung thuc hien")
            threshold = fields.get("yeu cau can dat")
            if metric and known(metric["value"]):
                result.append({"metric": metric["value"], "threshold": threshold["value"] if threshold else "",
                               "source_ref": document["filename"] + "::" + metric["source"], "fields": record})
    return result


def parse_document(path, purpose, occurrence_namespace=None):
    from app.compat.bo_parser import parse_mop, stable_uid
    path = Path(path)
    content = path.read_bytes()
    digest = hashlib.sha256(content).hexdigest()
    uid = "artifact-" + stable_uid(occurrence_namespace or "standalone", path.name, digest)
    document = {"filename": path.name, "artifact_uid": uid, "sha256": digest,
                "purpose": str(purpose), "parser_version": PARSER_VERSION, "template_version": VERSION,
                "extraction_status": "PROCESSED", "content_status": "REQUIRES_REVIEW", "findings": [], "origin": "FILE"}
    findings = document["findings"]
    if purpose in {"MOP", "VIPA_SCRIPT", "ROLLBACK_SCRIPT"}:
        mop = parse_mop(path, occurrence_namespace=occurrence_namespace)
        document["mop"] = mop
        document["sections"] = mop_sections(content)
        document["template_version"] = mop_version(mop["sheets"])
        findings.extend({"code": f["code"], "source": f.get("source", ""), "detail": f["detail"], "severity": f["severity"]} for f in mop["findings"])
        for step in mop["steps"]:
            if step["phase"] == "unknown":
                findings.append(issue("UNKNOWN_PHASE", step["source"], msg("parsers.manual_package.unknown_phase")))
        if not mop["steps"]:
            findings.append(issue("EMPTY_MOP", path.name, msg("parsers.manual_package.empty_mop")))
            document["extraction_status"] = "PARTIAL"
        if not mop["nodes"]:
            findings.append(issue("MISSING_NODES", path.name, msg("parsers.manual_package.missing_nodes")))
        # Completeness is separate from being able to decode every worksheet.
        for section in document["sections"]:
            if normalize(section["sheet"]) not in {"mop info", "change executors"}:
                continue
            required_labels = {"ma mop", "ten mop", "nguoi viet", "muc dich thay doi", "ho va ten", "don vi", "vai tro"}
            for record in section["records"]:
                for field in record:
                    if normalize(field["field"]) in required_labels and not known(field["value"]):
                        findings.append(issue("INCOMPLETE_MOP_FIELD", field["source"], msg("parsers.manual_package.incomplete_mop_field", field=field["field"])))
    elif purpose == "GUIDE":
        guide = parse_guide(content)
        if not guide.pop("recognized"):
            raise TemplateError(msg("parsers.manual_package.guide_unrecognized"))
        document.update(guide)
        if not document["parameters"] and not any(f["value"] for f in document["guide_fields"]):
            document["extraction_status"] = "PARTIAL"
            findings.append(issue("EMPTY_GUIDE", path.name, msg("parsers.manual_package.empty_guide")))
        for record in document["parameters"]:
            if record["missing_fields"]:
                findings.append(issue("INCOMPLETE_PARAMETER", record["source_refs"].get("parameter", path.name), ", ".join(record["missing_fields"])))
        for field in document["guide_fields"]:
            if field["state"] != "EXTRACTED":
                findings.append(issue("GUIDE_FIELD_REVIEW", "; ".join(field["source_refs"]) or path.name, field["label"] + ": " + field["state"]))
        if not document["parameters"]:
            findings.append(issue("PARAMETERS_NOT_PROVIDED", path.name, msg("parsers.manual_package.parameters_not_provided")))
    elif purpose in {"CHECKLIST", "FORM_TEST"}:
        parsed = parse_tables(content)
        if parsed["purpose"] != purpose:
            raise TemplateError(msg("parsers.manual_package.purpose_mismatch"))
        document.update(parsed)
        for record in document["records"]:
            record.update(uid="test-" + stable_uid(uid, record["source"]), artifact_uid=uid, origin="FILE")
            if record["missing_fields"]:
                findings.append(issue("INCOMPLETE_RECORD", record["source"], ", ".join(record["missing_fields"])))
            if record["status"] == "NOT_RUN":
                findings.append(issue("TEST_NOT_RUN", record["actual_source"], msg("parsers.manual_package.test_not_run"), "INFO"))
        if not document["records"] or document["warnings"]:
            document["extraction_status"] = "PARTIAL"
        if not document["records"]:
            findings.append(issue("EMPTY_TABLE", path.name, msg("parsers.manual_package.empty_table")))
        findings.extend(issue("SHEET_NOT_PARSED", path.name, warning) for warning in document["warnings"])
    else:
        raise TemplateError(msg("parsers.manual_package.no_parser_for_purpose"))
    document["content_status"] = "INCOMPLETE" if any(f["severity"] != "INFO" and f["code"] != "ACTION_RULE_INFERRED" for f in findings) else "REQUIRES_REVIEW"
    return document


def test_view(document):
    """Retain the existing BO test table contract, including Checklist evidence."""
    cases = []
    for record in document["records"]:
        row = {key: "" for key in ("sequence", "region", "province", "system", "scale", "service", "conditions", "case", "method", "expected", "actual", "test_info", "note")}
        row.update(record)
        if document["purpose"] == "CHECKLIST":
            row.update(system=record.get("node", ""), case=record.get("command", ""), method=record.get("command", ""))
        cases.append(row)
    return {**document, "cases": cases, "warnings": [f["detail"] for f in document["findings"] if f["code"] in {"SHEET_NOT_PARSED", "EMPTY_TABLE"}]}


def command_pairs(mop, prefix=""):
    """Pair rollback only on the same source row, node and task; never by position."""
    pairs = []
    rollbacks = {(s["row"], s["node"], s.get("task_uid")): s for s in mop["steps"] if s["source_phase"] == "rollback"}
    used = set()
    for step in mop["steps"]:
        if step["source_phase"] == "rollback":
            continue
        rb = rollbacks.get((step["row"], step["node"], step.get("task_uid"))) if step["source_phase"] == "change" else None
        if rb:
            used.add(rb["uid"])
        pairs.append({"step_no": len(pairs) + 1, "phase": {"before": "PRE_CHECK", "change": "EXECUTE", "after": "POST_CHECK"}.get(step["phase"], "UNKNOWN"),
                      "node": step["node"], "description": step["action"], "command": step["command"], "expected_output": step["expected"],
                      "rollback_command": rb["command"] if rb else None, "rollback_expected": rb["expected"] if rb else None,
                      "source_ref": prefix + step["source"], "rollback_source_ref": prefix + rb["source"] if rb else None,
                      "is_symmetric": bool(rb), "field_states": step["field_states"]})
    for step in mop["steps"]:
        if step["source_phase"] == "rollback" and step["uid"] not in used:
            pairs.append({"step_no": len(pairs) + 1, "phase": "ROLLBACK", "node": step["node"], "description": step["action"],
                          "command": step["command"], "expected_output": step["expected"], "source_ref": prefix + step["source"], "is_symmetric": False,
                          "field_states": step["field_states"]})
    return pairs


def reconcile(documents):
    documents = sorted(documents, key=lambda doc: doc["filename"])
    findings = []
    mops = [doc["mop"] for doc in documents if "mop" in doc]
    node_keys = {normalize(value) for mop in mops for node in mop["declared_nodes"] for value in (node["name"], node.get("ip", "")) if value}
    for doc in documents:
        def add(code, source, detail):
            findings.append(issue(code, doc["filename"] + "::" + source, detail))
        if doc["purpose"] == "GUIDE":
            for parameter in doc["parameters"]:
                device = parameter.get("device", "")
                if known(device):
                    for token in device.splitlines():
                        if normalize(token) not in node_keys:
                            add("DEVICE_SCOPE_REVIEW", parameter["source_refs"].get("device", ""), msg("parsers.manual_package.device_scope_review", token=token))
                if not known(parameter.get("value")):
                    add("UNRESOLVED_PARAMETER", parameter["source_refs"].get("value", ""), msg("parsers.manual_package.unresolved_parameter_value"))
            tests = [r for other in documents if other["purpose"] == "FORM_TEST" for r in other.get("records", [])]
            for field in doc["guide_fields"]:
                if field["label"] == "Test case" and field["state"] == "EXTRACTED":
                    labels = {normalize(r.get(key)) for r in tests for key in ("case", "system", "service") if known(r.get(key))}
                    if normalize(field["value"]) not in labels:
                        add("TEST_COVERAGE_REVIEW", "; ".join(field["source_refs"]), msg("parsers.manual_package.test_coverage_review"))
        if doc["purpose"] == "CHECKLIST":
            for row in doc["records"]:
                if known(row.get("node")) and normalize(row["node"]) not in node_keys:
                    add("CHECKLIST_SCOPE_REVIEW", row["source_refs"]["node"], msg("parsers.manual_package.checklist_scope_review", node=row["node"]))
        if "mop" in doc:
            declared = {normalize(value) for node in doc["mop"]["declared_nodes"] for value in (node["name"], node.get("ip", "")) if value}
            # one finding per undeclared node (named, first cell, step count) instead of one per step
            undeclared: dict[str, list[str]] = {}
            for step in doc["mop"]["steps"]:
                if step["field_states"]["node"] == "EXTRACTED" and normalize(step["node"]) not in declared and normalize(step.get("ip")) not in declared:
                    undeclared.setdefault(step["node"], []).append(step["source"])
                if value_state(step["command"]) == "PLACEHOLDER":
                    add("UNRESOLVED_PARAMETER", step["source"], msg("parsers.manual_package.unresolved_parameter_command"))
            for node, sources in undeclared.items():
                add("MOP_NODE_SCOPE_REVIEW", sources[0],
                    msg("parsers.manual_package.mop_node_scope_review", node=node, count=len(sources)))
            # one finding per MOP: the per-node rollback check (crosscheck XCHK-ROLLBACK-*) says which change is not undone
            missing = [pair["source_ref"] for pair in command_pairs(doc["mop"])
                       if pair["phase"] == "EXECUTE" and known(pair["command"]) and not known(pair.get("rollback_command"))]
            if missing:
                add("ROLLBACK_REVIEW", missing[0],
                    msg("parsers.manual_package.rollback_review", count=len(missing), first=missing[0]))
    return findings
