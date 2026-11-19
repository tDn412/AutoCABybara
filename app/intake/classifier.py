from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import PurePosixPath

from app.intake.models import ArtifactPurpose, ArtifactSupport
from app.text import msg, term


PURPOSE_LABELS = {
    ArtifactPurpose.MOP: msg("intake.classifier.label_mop"),
    ArtifactPurpose.GUIDE: msg("intake.classifier.label_guide"),
    ArtifactPurpose.KPI: msg("intake.classifier.label_kpi"),
    ArtifactPurpose.FORM_TEST: msg("intake.classifier.label_form_test"),
    ArtifactPurpose.CHECKLIST: "Checklist",
    ArtifactPurpose.WORK_ORDER: "Work Order",
    ArtifactPurpose.CR_EXPORT: msg("intake.classifier.label_cr_export"),
    ArtifactPurpose.VIPA_SCRIPT: msg("intake.classifier.label_vipa_script"),
    ArtifactPurpose.ROLLBACK_SCRIPT: msg("intake.classifier.label_rollback_script"),
    ArtifactPurpose.PACKAGE: msg("intake.classifier.label_package"),
    ArtifactPurpose.UNKNOWN: msg("intake.classifier.label_unknown"),
}


@dataclass
class Classification:
    purpose: ArtifactPurpose
    support: ArtifactSupport
    parser: str | None
    reasons: list[str] = field(default_factory=list)
    metadata: dict[str, object] = field(default_factory=dict)


def classify_artifact(relative_path: str, content: bytes) -> Classification:
    path = PurePosixPath(relative_path)
    name = path.name.lower()
    extension = path.suffix.lower()

    if name.startswith(".~lock.") or name.startswith("~$"):
        return Classification(ArtifactPurpose.UNKNOWN, ArtifactSupport.IGNORED, None, [msg("intake.classifier.office_lock_file")])
    if extension == ".xlsx":
        from app.parsers.manual_contract import workbook, mop_structure, mop_version, table_contract
        from app.compat.bo_parser import canonical_sheet_key
        try:
            with workbook(content) as book:
                sheets = list(book.sheetnames)
                normalized = {canonical_sheet_key(sheet) for sheet in sheets}
                metadata = {"sheet_names": sheets, "sheet_count": len(sheets)}
                mop_hint = bool(normalized & {"execute", "check before change", "check after change"}) or name.endswith("mop.xlsx")
                if mop_hint:
                    missing = mop_structure(book)
                    purpose = ArtifactPurpose.VIPA_SCRIPT if "vipa" in relative_path.lower() or "sr_vn" in name else ArtifactPurpose.MOP
                    metadata["template_version"] = mop_version(sheets)
                    return Classification(purpose, ArtifactSupport.PARTIAL if missing else ArtifactSupport.READY,
                                          "mop-xlsx-v1", missing or [msg("intake.classifier.mop_structure_readable")], metadata)
                contracts = [table_contract(sheet) for sheet in book]
                purposes = {contract[0] for contract in contracts if contract}
                if len(purposes) > 1:
                    return Classification(ArtifactPurpose.UNKNOWN, ArtifactSupport.PARTIAL, None,
                                          [msg("intake.classifier.workbook_mixed_forms")], metadata)
                if purposes:
                    purpose = ArtifactPurpose(next(iter(purposes)))
                    versions = {contract[1] for contract in contracts if contract}
                    metadata["template_version"] = next(iter(versions)) if len(versions) == 1 else "MIXED"
                    return Classification(purpose, ArtifactSupport.READY,
                                          "xlsx-checklist-v1" if purpose == ArtifactPurpose.CHECKLIST else "xlsx-form-test-v1",
                                          [msg("intake.classifier.headers_recognized")], metadata)
                purpose = ArtifactPurpose.CHECKLIST if "checklist" in name else ArtifactPurpose.FORM_TEST if "formtest" in name or "form test" in name else ArtifactPurpose.KPI if "kpi" in name else ArtifactPurpose.UNKNOWN
                return Classification(purpose, ArtifactSupport.PARTIAL, None, [msg("intake.classifier.table_structure_unsupported")], metadata)
        except Exception as error:
            return Classification(ArtifactPurpose.UNKNOWN, ArtifactSupport.INVALID, None, [msg("intake.classifier.workbook_unreadable", error=error)])
    if extension == ".docx":
        from app.parsers.manual_contract import parse_guide
        try:
            guide = parse_guide(content)
        except Exception as error:
            return Classification(ArtifactPurpose.UNKNOWN, ArtifactSupport.INVALID, None, [msg("intake.classifier.docx_invalid", error=error)])
        if guide["recognized"]:
            return Classification(ArtifactPurpose.GUIDE, ArtifactSupport.READY, "mop-docx-v1",
                                  [msg("intake.classifier.guide_table_recognized")],
                                  {"template_version": guide["template_version"]})
        purpose = ArtifactPurpose.CR_EXPORT if term("intake.classifier.cr_info_name_vi") in name or "thong tin cr" in name else ArtifactPurpose.GUIDE
        return Classification(purpose, ArtifactSupport.PARTIAL, None, [msg("intake.classifier.docx_guide_unmatched")])
    if extension == ".xls":
        purpose = ArtifactPurpose.KPI if "kpi" in name else ArtifactPurpose.UNKNOWN
        return Classification(purpose, ArtifactSupport.UNSUPPORTED, None, [msg("intake.classifier.legacy_xls")])
    if extension == ".zip":
        return Classification(ArtifactPurpose.PACKAGE, ArtifactSupport.PARTIAL, "zip-inventory-v1", [msg("intake.classifier.zip_inventory_only")])
    if extension in {".7z", ".msg"}:
        return Classification(ArtifactPurpose.PACKAGE, ArtifactSupport.UNSUPPORTED, None, [msg("intake.classifier.unsupported_extension", extension=extension)])
    return Classification(ArtifactPurpose.UNKNOWN, ArtifactSupport.UNSUPPORTED, None, [msg("intake.classifier.no_parser", extension=extension or msg('intake.classifier.no_extension'))])
