from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import PurePosixPath

from app.intake.models import ArtifactPurpose, ArtifactSupport


PURPOSE_LABELS = {
    ArtifactPurpose.MOP: "Kịch bản MOP",
    ArtifactPurpose.GUIDE: "Hướng dẫn thực hiện",
    ArtifactPurpose.KPI: "KPI giám sát",
    ArtifactPurpose.FORM_TEST: "Biểu mẫu kiểm thử",
    ArtifactPurpose.CHECKLIST: "Checklist",
    ArtifactPurpose.WORK_ORDER: "Work Order",
    ArtifactPurpose.CR_EXPORT: "Thông tin CR xuất từ hệ thống",
    ArtifactPurpose.VIPA_SCRIPT: "Kịch bản VIPA",
    ArtifactPurpose.ROLLBACK_SCRIPT: "Kịch bản rollback",
    ArtifactPurpose.PACKAGE: "Gói đính kèm",
    ArtifactPurpose.UNKNOWN: "Chưa xác định",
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
        return Classification(ArtifactPurpose.UNKNOWN, ArtifactSupport.IGNORED, None, ["Tệp khoá tạm của ứng dụng văn phòng"])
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
                                          "mop-xlsx-v1", missing or ["Cấu trúc MOP đọc được; chưa xác nhận nội dung đầy đủ"], metadata)
                contracts = [table_contract(sheet) for sheet in book]
                purposes = {contract[0] for contract in contracts if contract}
                if len(purposes) > 1:
                    return Classification(ArtifactPurpose.UNKNOWN, ArtifactSupport.PARTIAL, None,
                                          ["Workbook chứa nhiều loại biểu mẫu; cần tách file"], metadata)
                if purposes:
                    purpose = ArtifactPurpose(next(iter(purposes)))
                    versions = {contract[1] for contract in contracts if contract}
                    metadata["template_version"] = next(iter(versions)) if len(versions) == 1 else "MIXED"
                    return Classification(purpose, ArtifactSupport.READY,
                                          "xlsx-checklist-v1" if purpose == ArtifactPurpose.CHECKLIST else "xlsx-form-test-v1",
                                          ["Đã nhận diện tiêu đề bảng; chưa xác nhận nội dung đầy đủ"], metadata)
                purpose = ArtifactPurpose.CHECKLIST if "checklist" in name else ArtifactPurpose.FORM_TEST if "formtest" in name or "form test" in name else ArtifactPurpose.KPI if "kpi" in name else ArtifactPurpose.UNKNOWN
                return Classification(purpose, ArtifactSupport.PARTIAL, None, ["Chưa khớp cấu trúc bảng được hỗ trợ"], metadata)
        except Exception as error:
            return Classification(ArtifactPurpose.UNKNOWN, ArtifactSupport.INVALID, None, [f"Không đọc được cấu trúc workbook: {error}"])
    if extension == ".docx":
        from app.parsers.manual_contract import parse_guide
        try:
            guide = parse_guide(content)
        except Exception as error:
            return Classification(ArtifactPurpose.UNKNOWN, ArtifactSupport.INVALID, None, [f"DOCX không hợp lệ: {error}"])
        if guide["recognized"]:
            return Classification(ArtifactPurpose.GUIDE, ArtifactSupport.READY, "mop-docx-v1",
                                  ["Đã nhận diện bảng GUIDE; chưa xác nhận nội dung đầy đủ"],
                                  {"template_version": guide["template_version"]})
        purpose = ArtifactPurpose.CR_EXPORT if "thông tin cr" in name or "thong tin cr" in name else ArtifactPurpose.GUIDE
        return Classification(purpose, ArtifactSupport.PARTIAL, None, ["DOCX hợp lệ nhưng chưa khớp bảng GUIDE được hỗ trợ"])
    if extension == ".xls":
        purpose = ArtifactPurpose.KPI if "kpi" in name else ArtifactPurpose.UNKNOWN
        return Classification(purpose, ArtifactSupport.UNSUPPORTED, None, ["Định dạng XLS cũ cần chuyển sang XLSX"])
    if extension == ".zip":
        return Classification(ArtifactPurpose.PACKAGE, ArtifactSupport.PARTIAL, "zip-inventory-v1", ["Chỉ kiểm kê gói nén; chưa tự động thực thi tệp bên trong"])
    if extension in {".7z", ".msg"}:
        return Classification(ArtifactPurpose.PACKAGE, ArtifactSupport.UNSUPPORTED, None, [f"Chưa hỗ trợ định dạng {extension}"])
    return Classification(ArtifactPurpose.UNKNOWN, ArtifactSupport.UNSUPPORTED, None, [f"Chưa có parser cho {extension or 'tệp không phần mở rộng'}"])
