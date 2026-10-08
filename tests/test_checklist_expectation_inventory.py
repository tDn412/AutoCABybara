import openpyxl

from scripts.inventory_checklist_expectations import inventory


def test_inventory_keeps_only_concrete_expected_rows_with_provenance(tmp_path):
    path = tmp_path / "sample.Checklist.xlsx"
    book = openpyxl.Workbook()
    sheet = book.active
    sheet.append(["Node mạng", "Mô tả hành động", "Lệnh thực hiện", "Kết quả mong muốn", "Kết quả"])
    sheet.append(["PE-01", "Kiểm tra", "show version", "Version 21", "OK/NOK"])
    sheet.append(["PE-01", "Checklist sau_{Mô tả hành động}", "Lệnh thực hiện", "Kết quả mong muốn", None])
    book.save(path)
    result = inventory([tmp_path])
    assert result["files_scanned"] == 1
    assert result["candidate_rows"] == 1
    row = result["records"][0]
    assert row["expected_source"] == "Sheet!D2"
    assert row["actual_state"] == "UNKNOWN"
    assert row["capture_status"] == "NEEDS_CAPTURE"
    assert len(row["file_sha256"]) == 64
