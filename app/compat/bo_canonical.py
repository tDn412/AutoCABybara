"""Versioned, evidence-preserving contract sent to advisory services."""
import hashlib
import json
from datetime import datetime, timedelta, timezone

from app.text import term


SCHEMA_VERSION = "cab-document-snapshot/1.0"


def canonical_json(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def digest(value):
    return hashlib.sha256(canonical_json(value).encode("utf-8")).hexdigest()


def build_snapshot(cr, mops, guides=None, tests=None, attachments=None, gnoc=None, source_revision=None, package_findings=None):
    """Create an immutable payload without adding facts absent from the files.

    package_findings: checks across the files of the CR folder (Guide/Formtest/node list, see compat/bo_bundles.bundle_findings),
    carried so the evaluation job sees them like the per-MOP parser findings."""
    artifact_uids = {
        item.get("filename"): item.get("artifact_uid")
        for item in [*mops, *(guides or []), *(tests or [])]
        if item.get("filename") and item.get("artifact_uid")
    }
    manifest = [
        {
            "artifact_uid": artifact_uids.get(item.get("filename")),
            "filename": item.get("filename", ""),
            "role": item.get("role", "unknown"),
            "sha256": item.get("sha256", ""),
            "size": item.get("size", 0),
        }
        for item in (attachments or [])
    ]
    if not manifest:
        manifest = [
            {"artifact_uid": mop.get("artifact_uid"), "filename": mop.get("filename", ""), "role": "mop",
             "sha256": mop.get("hash", ""), "size": None}
            for mop in mops
        ]
    computed_revision = source_revision or digest({"source_system": cr.get("origin", "UNKNOWN"), "cr_id": cr["id"], "manifest": manifest})
    parsed = {
        "scripts": [
            {
                "artifact_uid": mop.get("artifact_uid"), "filename": mop.get("filename"), "mop_code": mop.get("mop_code"),
                "parser_contract": mop.get("parser_contract", {}), "sheets": mop.get("sheets", []),
                "nodes": mop.get("nodes", []), "declared_nodes": mop.get("declared_nodes", []),
                "tasks": mop.get("tasks", []), "steps": mop.get("steps", []),
                "findings": mop.get("findings", []), "ignored_rows": mop.get("ignored_rows", []),
                "coverage": mop.get("coverage", {}),
            }
            for mop in mops
        ],
        "guides": guides or [], "tests": tests or [], "gnoc": gnoc,
    }
    if package_findings:
        parsed["package_findings"] = package_findings
    parse_id = digest({"source_revision": computed_revision, "parsed": parsed})
    snapshot = {
        "schema_version": SCHEMA_VERSION, "source_system": cr.get("origin", "UNKNOWN"),
        "source_cr_id": cr["id"], "source_revision": computed_revision, "parse_id": parse_id,
        "captured_at": datetime.now(timezone.utc).isoformat(),
        "cr": {key: cr.get(key) for key in ("id", "title", "creator", "cab_user", "unit", "scope", "cr_type", "status")},
        "manifest": manifest, "parsed": parsed,
    }
    snapshot["snapshot_id"] = "snapshot-" + digest({key: snapshot[key] for key in snapshot if key != "captured_at"})[:24]
    return snapshot


# GNOC "Mang" (domain/category) field value -> CAB domain. Only exact, unambiguous labels; anything else stays unknown.
SCOPE_DOMAIN = {"IP": "IP_BROADBAND"}
# GNOC shows local time without an offset; every CR in this workspace is scheduled in Vietnam time.
GNOC_TZ = timezone(timedelta(hours=7))


def _gnoc_time(text):
    try:
        return datetime.strptime(str(text).strip(), "%d/%m/%Y %H:%M:%S").replace(tzinfo=GNOC_TZ).isoformat()
    except ValueError:
        return None


def source_fields(snapshot):
    """Facts copied from the CR record, GNOC page and MOP (state EXTRACTED, each with its source).

    The CAB rules use these without a reviewer step; a reviewer's CONFIRMED value always wins."""
    fields = {}
    cr = snapshot.get("cr", {})
    gnoc = snapshot.get("parsed", {}).get("gnoc") or {}
    cr_id = str(cr.get("id") or snapshot.get("source_cr_id") or "").strip()
    title = str(cr.get("title") or "").strip()
    gnoc_ref = f"GNOC:{gnoc.get('source_document') or cr_id}"
    if cr_id:
        fields["cr_id"] = {"state": "EXTRACTED", "value": cr_id, "evidence_refs": [f"CR:{cr_id}:metadata:id"]}
    if title:
        fields["title"] = {"state": "EXTRACTED", "value": title, "evidence_refs": [f"CR:{cr_id}:metadata:title"]}
    scope = str(gnoc.get("scope") or cr.get("scope") or "").strip().upper()
    if scope in SCOPE_DOMAIN:
        source = f"{gnoc_ref}:scope" if gnoc.get("scope") else f"CR:{cr_id}:metadata:scope"
        fields["domain"] = {"state": "EXTRACTED", "value": SCOPE_DOMAIN[scope], "evidence_refs": [source]}
    marks = (("t0_schedulable", "schedulable_at"), ("t1_execution_start", "start_at"),
             ("t2_post_check_done", "postcheck_done_at"), ("t3_work_end", "end_at"))
    window = {key: value for key, source in marks if (value := _gnoc_time(gnoc.get(source, "")))}
    if window:
        fields["time_window"] = {"state": "EXTRACTED", "value": window,
                                 "evidence_refs": [f"{gnoc_ref}:{source}" for key, source in marks if key in window]}
    # Facts the GNOC CR form records (first run / LAB report / core safeguards Section 9-13); absent means unknown.
    if isinstance(gnoc.get("first_time"), bool):
        fields["is_first_node_or_pilot"] = {"state": "EXTRACTED", "value": gnoc["first_time"], "evidence_refs": [f"{gnoc_ref}:first_time"]}
    if isinstance(gnoc.get("lab_verified"), bool):
        fields["has_lab_verification"] = {"state": "EXTRACTED", "value": gnoc["lab_verified"], "evidence_refs": [f"{gnoc_ref}:lab_report"]}
    if isinstance(gnoc.get("safeguards"), dict):
        fields["core_safeguards"] = {"state": "EXTRACTED", "value": gnoc["safeguards"], "evidence_refs": [f"{gnoc_ref}:workorders", f"{gnoc_ref}:attachments"]}
    if str(gnoc.get("province") or "").strip():
        fields["target_region"] = {"state": "EXTRACTED", "value": gnoc["province"].strip(), "evidence_refs": [f"{gnoc_ref}:province"]}

    nodes, refs, seen = [], [], set()
    for script in snapshot.get("parsed", {}).get("scripts", []):
        artifact_uid = script.get("artifact_uid") or script.get("filename") or "MOP"
        for step in script.get("steps", []):
            node = str(step.get("node") or "").strip()
            if not node or node == term("compat.bo_parser.unknown_node") or node in seen:
                continue
            seen.add(node)
            nodes.append(node)
            refs.append(f"{artifact_uid}:{step.get('source') or 'node'}")
    if nodes:
        fields["target_nodes"] = {"state": "EXTRACTED", "value": nodes, "evidence_refs": refs}
    return fields


def review_suggestions(snapshot):
    """Form defaults: the extracted facts plus candidates a reviewer must confirm."""
    suggestions = source_fields(snapshot)
    cr_id = suggestions.get("cr_id", {}).get("value", "")
    # A CR id family is only a candidate, never an automatically used domain.
    if "domain" not in suggestions and "_IP_" in cr_id.upper():
        suggestions["domain"] = {"state": "INFERRED", "value": "IP_BROADBAND",
                                 "evidence_refs": [f"CR:{cr_id}:metadata:id"]}
    return suggestions
