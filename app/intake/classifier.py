from __future__ import annotations

import io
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


def _xlsx_sheets(content: bytes) -> list[str]:
    import openpyxl

    workbook = openpyxl.load_workbook(io.BytesIO(content), read_only=True, data_only=True)
    try:
        return list(workbook.sheetnames)
    finally:
        workbook.close()


def classify_artifact(relative_path: str, content: bytes) -> Classification:
    path = PurePosixPath(relative_path)
    name = path.name.lower()
    extension = path.suffix.lower()

    if name.startswith(".~lock.") or name.startswith("~$"):
        return Classification(ArtifactPurpose.UNKNOWN, ArtifactSupport.IGNORED, None, ["Tệp khoá tạm của ứng dụng văn phòng"])
    if extension == ".xlsx":
        try:
            sheets = _xlsx_sheets(content)
        except Exception as error:
            return Classification(ArtifactPurpose.UNKNOWN, ArtifactSupport.INVALID, "openpyxl", [f"Không đọc được workbook: {error}"])
        normalized = {sheet.strip().casefold() for sheet in sheets}
        has_execute = bool(normalized & {"execute", "thực hiện thay đổi", "cac buoc thuc hien", "các bước thực hiện"})
        has_nodes = bool(normalized & {"affected nodes", "node mạng ah", "node mạng ảnh hưởng"})
        metadata = {"sheet_names": sheets, "sheet_count": len(sheets)}
        if has_execute and has_nodes:
            purpose = ArtifactPurpose.VIPA_SCRIPT if "vipa" in relative_path.lower() or "sr_vn" in name else ArtifactPurpose.MOP
            return Classification(purpose, ArtifactSupport.READY, "mop-xlsx-v1", ["Nhận diện theo cấu trúc sheet MOP chuẩn"], metadata)
        if "form file mop" in name or name.endswith("mop.xlsx"):
            return Classification(ArtifactPurpose.MOP, ArtifactSupport.READY, "mop-xlsx-v1", ["Kịch bản MOP theo mẫu chuẩn"], metadata)
        if "formtest" in name or "form test" in name or "flow run information" in normalized:
            return Classification(ArtifactPurpose.FORM_TEST, ArtifactSupport.READY, "xlsx-form-test-v1", ["Biểu mẫu kiểm thử nghiệp vụ sau tác động / rollback"], metadata)
        if "kpi" in name or any("kpi" in sheet for sheet in normalized):
            return Classification(ArtifactPurpose.KPI, ArtifactSupport.PARTIAL, "xlsx-kpi-v1", ["Workbook KPI phụ trợ"], metadata)
        if "checklist" in name:
            return Classification(ArtifactPurpose.CHECKLIST, ArtifactSupport.READY, "xlsx-checklist-v1", ["Bảng kiểm tra điều kiện và tham số an toàn"], metadata)
        return Classification(ArtifactPurpose.UNKNOWN, ArtifactSupport.PARTIAL, "openpyxl", ["Workbook chưa khớp chữ ký MOP/KPI"], metadata)
    if extension == ".docx":
        if "hướng dẫn" in name or "huong dan" in name or "guide" in name:
            return Classification(ArtifactPurpose.GUIDE, ArtifactSupport.READY, "mop-docx-v1", ["Hướng dẫn thực hiện và tham số đầu vào"])
        if "checklist" in name:
            return Classification(ArtifactPurpose.CHECKLIST, ArtifactSupport.READY, "mop-docx-v1", ["Checklist kiểm tra điều kiện an toàn"])
        if "thông tin cr" in name or "thong tin cr" in name:
            return Classification(ArtifactPurpose.CR_EXPORT, ArtifactSupport.PARTIAL, "docx-text-v1", ["Có thể là tài liệu ảnh/chụp màn hình"])
        return Classification(ArtifactPurpose.GUIDE, ArtifactSupport.PARTIAL, "mop-docx-v1", ["DOCX được coi là tài liệu hướng dẫn phụ trợ"])
    if extension == ".xls":
        purpose = ArtifactPurpose.KPI if "kpi" in name else ArtifactPurpose.UNKNOWN
        return Classification(purpose, ArtifactSupport.UNSUPPORTED, None, ["Định dạng XLS cũ cần chuyển sang XLSX"])
    if extension == ".zip":
        return Classification(ArtifactPurpose.PACKAGE, ArtifactSupport.PARTIAL, "zip-inventory-v1", ["Chỉ kiểm kê gói nén; chưa tự động thực thi tệp bên trong"])
    if extension in {".7z", ".msg"}:
        return Classification(ArtifactPurpose.PACKAGE, ArtifactSupport.UNSUPPORTED, None, [f"Chưa hỗ trợ định dạng {extension}"])
    return Classification(ArtifactPurpose.UNKNOWN, ArtifactSupport.UNSUPPORTED, None, [f"Chưa có parser cho {extension or 'tệp không phần mở rộng'}"])
