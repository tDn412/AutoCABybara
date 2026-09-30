#!/usr/bin/env python3
"""
AutoCAB CR Package Validator
Validates whether a CR manual package directory conforms to the 4-file standard template:
  1. Form file MOP.xlsx (or *.MOP.xlsx / MOP.xlsx)
  2. Form file GUIDE.docx (or *.GUIDE.docx / GUIDE.docx)
  3. Form file Checklist.xlsx (or *.Checklist.xlsx / Checklist.xlsx)
  4. Form file Formtest.xlsx (or *.Formtest.xlsx / Formtest.xlsx)
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

# Add project root to sys.path
PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from app.compat.bo_parser import parse_mop
from app.intake.classifier import classify_artifact
from app.intake.models import ArtifactPurpose, ArtifactSupport


STANDARD_PURPOSES = {
    ArtifactPurpose.MOP: "Kịch bản MOP (*.xlsx)",
    ArtifactPurpose.GUIDE: "Hướng dẫn thực hiện (*.docx)",
    ArtifactPurpose.CHECKLIST: "Checklist an toàn (*.xlsx/docx)",
    ArtifactPurpose.FORM_TEST: "Biểu mẫu kiểm thử (*.xlsx)",
}


def validate_cr_folder(folder_path: Path) -> dict:
    if not folder_path.exists() or not folder_path.is_dir():
        return {
            "valid": False,
            "error": f"Thư mục không tồn tại: {folder_path}",
            "artifacts": [],
            "missing": list(STANDARD_PURPOSES.values()),
        }

    files = [p for p in folder_path.iterdir() if p.is_file() and not p.name.startswith((".", "~$"))]
    found_purposes = set()
    artifacts_report = []

    for file in sorted(files, key=lambda f: f.name):
        try:
            content = file.read_bytes()
            cl = classify_artifact(file.name, content)
            found_purposes.add(cl.purpose)
            
            mop_details = None
            if cl.purpose == ArtifactPurpose.MOP:
                try:
                    mop_data = parse_mop(file)
                    mop_details = {
                        "commands_count": len(mop_data.get("commands", [])),
                        "errors": mop_data.get("errors", []),
                        "warnings": mop_data.get("warnings", []),
                    }
                except Exception as e:
                    mop_details = {"parse_error": str(e)}

            artifacts_report.append({
                "filename": file.name,
                "size_bytes": len(content),
                "purpose": cl.purpose.value,
                "purpose_label": STANDARD_PURPOSES.get(cl.purpose, cl.purpose.value),
                "support": cl.support.value,
                "parser": cl.parser,
                "reasons": cl.reasons,
                "mop_details": mop_details,
            })
        except Exception as e:
            artifacts_report.append({
                "filename": file.name,
                "size_bytes": file.stat().st_size,
                "purpose": "ERROR",
                "purpose_label": "Lỗi đọc tệp",
                "support": "INVALID",
                "parser": None,
                "reasons": [str(e)],
                "mop_details": None,
            })

    missing = []
    for purpose, label in STANDARD_PURPOSES.items():
        if purpose not in found_purposes:
            missing.append(label)

    is_valid = len(missing) == 0 and all(
        a["support"] in (ArtifactSupport.READY.value, ArtifactSupport.PARTIAL.value)
        for a in artifacts_report
    )

    return {
        "valid": is_valid,
        "folder": str(folder_path),
        "total_files": len(files),
        "artifacts": artifacts_report,
        "missing": missing,
        "completeness_percent": round(100 * (len(STANDARD_PURPOSES) - len(missing)) / len(STANDARD_PURPOSES)),
    }


def main():
    parser = argparse.ArgumentParser(description="Kiểm tra tính tuân thủ gói hồ sơ CR theo mẫu chuẩn AutoCAB")
    parser.add_argument("folder", help="Đường dẫn tới thư mục hồ sơ CR cần kiểm tra")
    parser.add_argument("--json", action="store_true", help="Xuất kết quả định dạng JSON")
    args = parser.parse_args()

    target = Path(args.folder).resolve()
    result = validate_cr_folder(target)

    if args.json:
        import json
        print(json.dumps(result, ensure_ascii=False, indent=2))
        sys.exit(0 if result["valid"] else 1)

    print("=" * 65)
    print(" BÁO CÁO THẨM ĐỊNH GÓI HỒ SƠ CR (AUTOCAB SPEC 4 FILES)")
    print(f" Thư mục: {result.get('folder', target)}")
    print(f" Độ hoàn thiện: {result.get('completeness_percent', 0)}%")
    print("=" * 65)

    print("\n[DANH SÁCH TỆP TRONG GÓI]")
    for a in result.get("artifacts", []):
        icon = "✅" if a["support"] == "READY" else ("⚠️" if a["support"] == "PARTIAL" else "❌")
        print(f" {icon} {a['filename']} ({a['size_bytes']} bytes)")
        print(f"    - Loại tài liệu: {a['purpose_label']} [{a['purpose']}]")
        print(f"    - Bộ phân tích:  {a['parser'] or 'Không'}")
        if a["reasons"]:
            print(f"    - Ghi chú:       {', '.join(a['reasons'])}")
        if a.get("mop_details"):
            md = a["mop_details"]
            if "parse_error" in md:
                print(f"    - ❌ Lỗi cú pháp MOP: {md['parse_error']}")
            else:
                print(f"    - Số bước trích xuất: {md.get('commands_count', 0)}")
                if md.get("warnings"):
                    print(f"    - Cảnh báo MOP: {len(md['warnings'])}")

    if result.get("missing"):
        print("\n[TÀI LIỆU CÒN THIẾU SO VỚI BỘ MẪU CHUẨN]")
        for m in result["missing"]:
            print(f" ❌ Thiếu: {m}")
    else:
        print("\n🎉 Gói hồ sơ đầy đủ cả 4 tài liệu chuẩn theo quy định AutoCAB.")

    print("\n" + "=" * 65)
    if result["valid"]:
        print(" KẾT LUẬN: ĐẠT TIÊU CHUẨN (Sẵn sàng nạp vào AutoCAB)")
        sys.exit(0)
    else:
        print(" KẾT LUẬN: CHƯA ĐẠT (Cần bổ sung tài liệu còn thiếu)")
        sys.exit(1)


if __name__ == "__main__":
    main()
