from __future__ import annotations

import argparse
import hashlib
import ipaddress
import json
import re
import subprocess
import sys
import zipfile
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path, PurePosixPath
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from app.intake.classifier import PURPOSE_LABELS, classify_artifact
from app.intake.models import ArtifactPurpose
from app.mop.parser import MOPParser
from app.experimental.bo_ip_extractor import extract_mop_metadata_sheets


CORPUS_ROOTS = (ROOT / "BO_IP" / "CR Manual", ROOT / "BO_IP" / "CAB mock data")
DEFAULT_OUTPUT = ROOT / "outputs" / "parser-review" / "cr-corpus-2026-09-24"
MOP_PURPOSES = {ArtifactPurpose.MOP, ArtifactPurpose.VIPA_SCRIPT}
GENERIC_NAMES = {
    "vnm", "none", "n/a", "na", "unknown", "khu vực phục vụ",
    "tên node mạng liên quan", "tên node mạng ảnh hưởng",
    "tên node mạng/ip node mạng/đường dẫn vào 1 phần mềm",
}
IPV4 = re.compile(r"(?<![\d.])(?:\d{1,3}\.){3}\d{1,3}(?![\d.])")


def _dump(value: Any) -> Any:
    if hasattr(value, "model_dump"):
        return value.model_dump(mode="json")
    if isinstance(value, dict):
        return {str(key): _dump(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_dump(item) for item in value]
    return value


def _safe_ip(value: str | None) -> str | None:
    if not value:
        return None
    match = IPV4.search(str(value))
    if not match:
        return None
    try:
        return str(ipaddress.ip_address(match.group(0)))
    except ValueError:
        return None


def _clean_name(value: str | None) -> str:
    name = str(value or "").strip()
    for match in IPV4.findall(name):
        name = name.replace(match, " ")
    name = re.sub(r"[()\[\],;]+", " ", name)
    return re.sub(r"\s+", " ", name).strip(" -–—")


def _is_candidate_name(name: str) -> bool:
    folded = name.casefold().strip()
    if not folded or folded in GENERIC_NAMES or len(name) < 4:
        return False
    if _safe_ip(name):
        return False
    if folded.startswith(("tên ", "khu vực ", "vd ", "ví dụ ")):
        return False
    return bool(re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.@:-]*", name))


def _logical_cr_key(source_ref: str, title: str) -> str:
    path = PurePosixPath(source_ref.split("::", 1)[0])
    parts = path.parts
    if len(parts) >= 3 and parts[1] == "CR Manual":
        return parts[2]
    clean_title = re.sub(r"\.(?:MOP|TEST|FORMTEST)$", "", title, flags=re.IGNORECASE)
    return clean_title or path.stem


def _base_record(source_ref: str, filename: str, content: bytes) -> dict[str, Any]:
    classification = classify_artifact(source_ref, content)
    return {
        "source_ref": source_ref,
        "filename": filename,
        "sha256": hashlib.sha256(content).hexdigest(),
        "size_bytes": len(content),
        "purpose": classification.purpose.value,
        "purpose_label": PURPOSE_LABELS[classification.purpose],
        "support_status": classification.support.value,
        "parser": classification.parser,
        "classification_reasons": classification.reasons,
        "classification_metadata": classification.metadata,
    }


def _parse_xlsx(content: bytes, source_ref: str, filename: str, parser: MOPParser, llm: bool) -> dict[str, Any]:
    record = _base_record(source_ref, filename, content)
    if record["support_status"] != "READY" or record["purpose"] not in {p.value for p in MOP_PURPOSES}:
        record["parse_status"] = "NOT_PARSED_BY_MOP_ENGINE"
        return record

    details = parser.parse_workbook_details(content, mop_id=record["sha256"][:16], title=Path(filename).stem)
    commands = [_dump(item) for item in details.get("paired_commands", [])]
    for command in commands:
        if command.get("source_ref"):
            command["source_ref"] = f"{source_ref}::{command['source_ref']}"
    nodes = [_dump(item) for item in details.get("nodes", [])]
    record.update({
        "parse_status": "PARSED",
        "metadata": details.get("metadata", {}),
        "nodes": nodes,
        "paired_commands": commands,
        "kpi_metrics": [_dump(item) for item in details.get("kpi_metrics", [])],
        "phase_counts": {
            key: len(details.get(key, []))
            for key in ("pre_checks", "execution_steps", "rollback_steps", "post_checks")
        },
        "llm_parse": {"status": "NOT_RUN"},
        "action_status": "UNVERIFIED",
        "action_warning": "MOPParser has a REBOOT default when it cannot infer an action; check this value against the source MOP.",
    })
    if "::" not in source_ref:
        try:
            bo_result = extract_mop_metadata_sheets(str(ROOT / source_ref))
            record["bo_ip_extractor"] = {
                "affected_nodes": [_dump(item) for item in bo_result.get("affected_nodes", [])],
                "kpi_thresholds": bo_result.get("kpi_thresholds", []),
            }
        except Exception as error:
            record["bo_ip_extractor"] = {"error": type(error).__name__, "affected_nodes": []}
    else:
        record["bo_ip_extractor"] = {"status": "NOT_AVAILABLE_FOR_ARCHIVE_MEMBER", "affected_nodes": []}
    return record


def _parse_docx(content: bytes, source_ref: str, filename: str, parser: MOPParser) -> dict[str, Any]:
    record = _base_record(source_ref, filename, content)
    if Path(filename).suffix.casefold() != ".docx":
        record["parse_status"] = "UNSUPPORTED_FORMAT"
        return record
    bundle = parser.parse_docx(content, mop_id=record["sha256"][:16], title=Path(filename).stem)
    data = bundle.model_dump(mode="json", exclude={"raw_content"})
    record.update({
        "parse_status": "PARSED_NARRATIVE",
        "guide_bundle": data,
        "step_counts": {
            "pre_checks": len(bundle.pre_checks),
            "execution_steps": len(bundle.execution_steps),
            "post_checks": len(bundle.post_checks),
            "rollback_steps": len(bundle.rollback_steps),
        },
    })
    return record


def _zip_members(content: bytes, source_ref: str) -> list[tuple[str, bytes]]:
    members: list[tuple[str, bytes]] = []
    try:
        with zipfile.ZipFile(__import__("io").BytesIO(content)) as archive:
            total = 0
            for item in archive.infolist():
                if item.is_dir() or item.file_size > 30 * 1024 * 1024:
                    continue
                total += item.file_size
                if total > 100 * 1024 * 1024:
                    break
                if Path(item.filename).suffix.casefold() in {".xlsx", ".docx"}:
                    members.append((f"{source_ref}::{item.filename}", archive.read(item)))
    except (zipfile.BadZipFile, OSError):
        return []
    return members


def _add_asset_evidence(graph: dict[str, Any], record: dict[str, Any]) -> None:
    if record.get("parse_status") != "PARSED":
        return
    source_ref = record["source_ref"]
    title = str(record.get("metadata", {}).get("title") or Path(record["filename"]).stem)
    cr_key = _logical_cr_key(source_ref, title)
    cr_id = "cr-candidate:" + hashlib.sha256(cr_key.casefold().encode()).hexdigest()[:16]
    if cr_id not in graph["node_by_id"]:
        graph["nodes"].append({
            "id": cr_id, "type": "CRCandidate", "name": cr_key,
            "authority": "CR_DOCUMENT_ONLY", "verified": False,
        })
        graph["node_by_id"][cr_id] = graph["nodes"][-1]

    node_evidence = [("MOPParser", item) for item in record.get("nodes", [])]
    node_evidence.extend(("BOIPExtractor", item) for item in record.get("bo_ip_extractor", {}).get("affected_nodes", []))
    seen_evidence: set[tuple[str, str, str]] = set()
    for extractor, parsed_node in node_evidence:
        raw_name = str(parsed_node.get("name") or parsed_node.get("node_name") or "")
        raw_ip = _safe_ip(str(parsed_node.get("ip") or parsed_node.get("ip_address") or ""))
        clean_name = _clean_name(raw_name)
        evidence_key = (clean_name.casefold(), raw_ip or "", extractor)
        if evidence_key in seen_evidence:
            continue
        seen_evidence.add(evidence_key)
        if not _is_candidate_name(clean_name):
            graph["rejected_target_rows"].append({
                "source_ref": source_ref, "parser": extractor, "raw": parsed_node,
                "reason": "Tên node rỗng, dạng tiêu đề/placeholder hoặc chỉ là IP; cần người rà soát.",
            })
            continue
        key = clean_name.casefold()
        asset_id = "asset-candidate:" + hashlib.sha256(key.encode()).hexdigest()[:16]
        if asset_id not in graph["node_by_id"]:
            asset = {
                "id": asset_id, "type": "AssetCandidate", "name": clean_name,
                "normalized_name": key, "authority": "CR_DOCUMENT_ONLY",
                "verified": False, "candidate_ips": [], "reported_areas": [],
                "candidate_kind": "UNCLASSIFIED",
            }
            graph["nodes"].append(asset)
            graph["node_by_id"][asset_id] = asset
        asset = graph["node_by_id"][asset_id]
        area = str(parsed_node.get("area") or parsed_node.get("region") or "").strip()
        if area and area.casefold() not in {"vnm", "none", "n/a"} and area not in asset["reported_areas"]:
            asset["reported_areas"].append(area)
        graph["edges"].append({
            "source": cr_id, "target": asset_id, "type": "CR_TARGET_EVIDENCE",
            "verified_topology_edge": False,
            "evidence": {"source_ref": source_ref, "parser": extractor, "raw_target": parsed_node},
        })
        if raw_ip:
            if raw_ip not in asset["candidate_ips"]:
                asset["candidate_ips"].append(raw_ip)
            ip_id = "address-candidate:" + hashlib.sha256(raw_ip.encode()).hexdigest()[:16]
            if ip_id not in graph["node_by_id"]:
                graph["nodes"].append({
                    "id": ip_id, "type": "IPAddressCandidate", "address": raw_ip,
                    "authority": "CR_DOCUMENT_ONLY", "verified": False,
                    "address_role": "UNKNOWN", "vrf_id": None,
                })
                graph["node_by_id"][ip_id] = graph["nodes"][-1]
            graph["edges"].append({
                "source": asset_id, "target": ip_id, "type": "CR_RECORDS_ADDRESS_FOR",
                "verified_topology_edge": False,
                "evidence": {"source_ref": source_ref, "parser": extractor, "raw_target": parsed_node},
            })


def _annotate(record: dict[str, Any]) -> None:
    from app.parsers.package_llm import MAX_ANNOTATED_STEPS, annotate_package_steps

    commands = record.get("paired_commands", [])
    if not commands:
        record["llm_parse"] = {"status": "SKIPPED", "reason": "No parsed command rows."}
        return
    result = annotate_package_steps(commands[:MAX_ANNOTATED_STEPS])
    llm_result = result.model_dump(mode="json")
    llm_result["total_steps"] = len(commands)
    if len(commands) > MAX_ANNOTATED_STEPS:
        llm_result["status"] = "PARTIAL" if result.annotated_steps else "FAILED"
        llm_result.setdefault("warnings", []).append(
            f"Giới hạn chú giải hiện tại: đã gửi {MAX_ANNOTATED_STEPS}/{len(commands)} bước; phần còn lại chỉ có kết quả Parser Rule."
        )
    record["llm_parse"] = llm_result


def build(include_llm: bool, output_dir: Path) -> dict[str, Any]:
    parser = MOPParser()
    inventory: list[dict[str, Any]] = []
    parsed_records: list[dict[str, Any]] = []
    hashes: dict[str, str] = {}

    for corpus_root in CORPUS_ROOTS:
        if not corpus_root.exists():
            continue
        for path in sorted(corpus_root.rglob("*")):
            if not path.is_file() or path.name.startswith((".~lock.", "~$")):
                continue
            source_ref = path.relative_to(ROOT).as_posix()
            content = path.read_bytes()
            base = _base_record(source_ref, path.name, content)
            digest = base["sha256"]
            if digest in hashes:
                base["parse_status"] = "DUPLICATE_CONTENT"
                base["duplicate_of"] = hashes[digest]
                inventory.append(base)
                continue
            hashes[digest] = source_ref

            suffix = path.suffix.casefold()
            if suffix == ".xlsx":
                record = _parse_xlsx(content, source_ref, path.name, parser, include_llm)
                inventory.append({key: value for key, value in record.items() if key not in {"metadata", "nodes", "paired_commands", "kpi_metrics", "guide_bundle"}})
                if record.get("parse_status") == "PARSED":
                    if include_llm:
                        _annotate(record)
                    parsed_records.append(record)
                continue
            if suffix == ".docx":
                record = _parse_docx(content, source_ref, path.name, parser)
                inventory.append({key: value for key, value in record.items() if key != "guide_bundle"})
                parsed_records.append(record)
                continue
            if suffix == ".zip":
                inventory.append({**base, "parse_status": "ARCHIVE_INVENTORIED"})
                for member_ref, member_content in _zip_members(content, source_ref):
                    name = PurePosixPath(member_ref.split("::", 1)[-1]).name
                    if name.casefold().endswith(".xlsx"):
                        member = _parse_xlsx(member_content, member_ref, name, parser, include_llm)
                        member["archive_parent"] = source_ref
                        if member.get("parse_status") == "PARSED":
                            if include_llm:
                                _annotate(member)
                            parsed_records.append(member)
                        inventory.append({key: value for key, value in member.items() if key not in {"metadata", "nodes", "paired_commands", "kpi_metrics", "guide_bundle"}})
                    else:
                        member = _parse_docx(member_content, member_ref, name, parser)
                        member["archive_parent"] = source_ref
                        parsed_records.append(member)
                        inventory.append({key: value for key, value in member.items() if key != "guide_bundle"})
                continue
            if suffix == ".7z":
                listing = subprocess.run(["7z", "l", "-slt", str(path)], capture_output=True, text=True, check=False)
                members = [line.partition(" = ")[2] for line in listing.stdout.splitlines() if line.startswith("Path = ")]
                inventory.append({**base, "parse_status": "UNSUPPORTED_ARCHIVE_CONTENT", "archive_members": members[1:]})
                continue
            inventory.append({**base, "parse_status": "UNSUPPORTED_OR_INVENTORY_ONLY"})

    graph: dict[str, Any] = {"nodes": [], "edges": [], "rejected_target_rows": [], "node_by_id": {}}
    for record in parsed_records:
        _add_asset_evidence(graph, record)
    graph["node_by_id"] = None
    graph_nodes = graph["nodes"]
    graph_edges = graph["edges"]

    # Conflicting addresses remain visible as diagnostics and are never resolved automatically.
    by_ip: dict[str, set[str]] = defaultdict(set)
    for node in graph_nodes:
        if node.get("type") == "AssetCandidate":
            for address in node.get("candidate_ips", []):
                by_ip[address].add(node["id"])
    diagnostics = [
        {"code": "IP_REFERENCED_BY_MULTIPLE_CANDIDATES", "address": address, "candidate_ids": sorted(ids)}
        for address, ids in by_ip.items() if len(ids) > 1
    ]
    diagnostics.extend(
        {"code": "ASSET_NAME_HAS_MULTIPLE_IPS", "asset_id": node["id"], "name": node["name"], "addresses": sorted(node["candidate_ips"])}
        for node in graph_nodes
        if node.get("type") == "AssetCandidate" and len(node.get("candidate_ips", [])) > 1
    )

    summary = Counter(item.get("parse_status", "UNKNOWN") for item in inventory)
    parsed_workbooks = [item for item in parsed_records if item.get("parse_status") == "PARSED"]
    all_commands = sum(len(item.get("paired_commands", [])) for item in parsed_workbooks)
    llm_summary = Counter(item.get("llm_parse", {}).get("status", "NOT_RUN") for item in parsed_workbooks)
    result = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "scope": [str(path.relative_to(ROOT)) for path in CORPUS_ROOTS],
        "authority_warning": "CR-derived candidate graph only. It is not an observed/authoritative production topology and must not be loaded as ground-truth inventory.",
        "inventory_summary": dict(summary),
        "parser_summary": {
            "parsed_xlsx": len(parsed_workbooks),
            "parsed_docx": sum(item.get("parse_status") == "PARSED_NARRATIVE" for item in parsed_records),
            "rule_commands": all_commands,
            "llm_statuses": dict(llm_summary),
        },
        "inventory": inventory,
        "parsed_files": parsed_records,
        "topology_candidate_graph": {
            "graph_kind": "CR_DERIVED_REVIEW_FIXTURE",
            "authority": "NON_AUTHORITATIVE",
            "nodes": graph_nodes,
            "edges": graph_edges,
            "rejected_target_rows": graph["rejected_target_rows"],
            "diagnostics": diagnostics,
            "limits": [
                "CR_TARGET_EVIDENCE và CR_RECORDS_ADDRESS_FOR là bằng chứng trong hồ sơ CR, không phải quan hệ topology đã xác minh.",
                "Không sinh CONNECTED_TO, HAS_INTERFACE, IN_VRF hoặc management-IP assignment khi CR không cung cấp bằng chứng đủ rõ.",
                "Tên/địa chỉ mâu thuẫn hoặc placeholder bị loại khỏi asset candidate và giữ trong rejected_target_rows.",
            ],
        },
    }
    output_dir.mkdir(parents=True, exist_ok=True)
    (output_dir / "cr_corpus_parser_results.json").write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    (output_dir / "cr_derived_candidate_topology.json").write_text(json.dumps(result["topology_candidate_graph"], ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    (output_dir / "summary.json").write_text(json.dumps({key: result[key] for key in ("generated_at", "scope", "authority_warning", "inventory_summary", "parser_summary")}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return result


def main() -> None:
    cli = argparse.ArgumentParser(description="Parse the local CR corpus and build a non-authoritative candidate graph.")
    cli.add_argument("--with-llm", action="store_true", help="Add grounded LLM annotations for up to the configured per-file limit.")
    cli.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT)
    args = cli.parse_args()
    result = build(args.with_llm, args.output_dir)
    print(json.dumps({
        "output_dir": str(args.output_dir),
        "inventory_summary": result["inventory_summary"],
        "parser_summary": result["parser_summary"],
        "candidate_graph_nodes": len(result["topology_candidate_graph"]["nodes"]),
        "candidate_graph_edges": len(result["topology_candidate_graph"]["edges"]),
        "rejected_target_rows": len(result["topology_candidate_graph"]["rejected_target_rows"]),
        "topology_diagnostics": result["topology_candidate_graph"]["diagnostics"],
    }, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
