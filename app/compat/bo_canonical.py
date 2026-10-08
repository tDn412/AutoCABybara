"""Versioned, evidence-preserving contract sent to advisory services."""
import hashlib
import json
from datetime import datetime, timezone


SCHEMA_VERSION = "cab-document-snapshot/1.0"


def canonical_json(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def digest(value):
    return hashlib.sha256(canonical_json(value).encode("utf-8")).hexdigest()


def build_snapshot(cr, mops, guides=None, tests=None, attachments=None, gnoc=None, source_revision=None):
    """Create an immutable payload without adding facts absent from the files."""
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
                "nodes": mop.get("nodes", []), "tasks": mop.get("tasks", []), "steps": mop.get("steps", []),
                "findings": mop.get("findings", []), "ignored_rows": mop.get("ignored_rows", []),
                "coverage": mop.get("coverage", {}),
            }
            for mop in mops
        ],
        "guides": guides or [], "tests": tests or [], "gnoc": gnoc,
    }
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


def review_suggestions(snapshot):
    """Return source-backed form defaults; a reviewer must still confirm them."""
    suggestions = {}
    cr = snapshot.get("cr", {})
    cr_id = str(cr.get("id") or snapshot.get("source_cr_id") or "").strip()
    title = str(cr.get("title") or "").strip()
    if cr_id:
        suggestions["cr_id"] = {
            "state": "EXTRACTED", "value": cr_id,
            "evidence_refs": [f"CR:{cr_id}:metadata:id"],
        }
    if title:
        suggestions["title"] = {
            "state": "EXTRACTED", "value": title,
            "evidence_refs": [f"CR:{cr_id}:metadata:title"],
        }

    # Explicit CR family is a candidate, never an automatically confirmed domain.
    if "_IP_" in cr_id.upper():
        suggestions["domain"] = {"state": "INFERRED", "value": "IP_BROADBAND",
                                 "evidence_refs": [f"CR:{cr_id}:metadata:id"]}

    nodes, refs, seen = [], [], set()
    for script in snapshot.get("parsed", {}).get("scripts", []):
        artifact_uid = script.get("artifact_uid") or script.get("filename") or "MOP"
        for step in script.get("steps", []):
            node = str(step.get("node") or "").strip()
            if not node or node == "Chung / chưa xác định" or node in seen:
                continue
            seen.add(node)
            nodes.append(node)
            refs.append(f"{artifact_uid}:{step.get('source') or 'node'}")
    if nodes:
        suggestions["target_nodes"] = {
            "state": "EXTRACTED", "value": nodes, "evidence_refs": refs,
        }
    return suggestions
