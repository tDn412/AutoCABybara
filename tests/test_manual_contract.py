from __future__ import annotations

import base64
import io
import hashlib
import shutil
import zipfile
from xml.sax.saxutils import escape
from pathlib import Path

import openpyxl
import pytest

from app.compat.bo_bundles import load_bundle, parse_tests, read_guide_docx
from app.compat.bo_parser import parse_mop
from app.intake.classifier import classify_artifact
from app.intake.models import CRPackageCreateRequest
from app.intake.service import CRPackageService
from app.mop.parser import MOPParser
from app.parsers.manual_contract import TemplateError, parse_tables, value_state
from app.parsers.manual_package import parse_document, reconcile

TEMPLATES = Path(__file__).resolve().parents[2] / "templates/cr_package_manual"


@pytest.fixture(autouse=True)
def offline(monkeypatch):
    monkeypatch.setenv("LLM_API_KEY", "")


def bytes_of(book):
    stream = io.BytesIO()
    book.save(stream)
    return stream.getvalue()


def upload(folder):
    files = []
    for path in sorted(folder.iterdir()):
        content = path.read_bytes()
        files.append(dict(relative_path=path.name, filename=path.name, size_bytes=len(content), content_base64=base64.b64encode(content).decode()))
    service = CRPackageService()
    package = service.create(CRPackageCreateRequest(package_name=folder.name, files=files))
    return service.process(package.package_id)


def test_source_templates_have_identical_hashes():
    hashes = {
        "Form file MOP.xlsx": "4aaf7efff0b76308ffbfa9790c907e0851b0121cb072495ea2366859d4031514",
        "Form file  GUIDE.docx": "670d0e29a5ec71feb0684c9753ac4d0d7675a8da91f49f72c1aa30b7ecba6e08",
        "Form file Checklist.xlsx": "6fa2bdd94a82298bea6296c39098093eb67dfd5efad042c2641a18dd50d9067a",
        "Form file Formtest.xlsx": "7213b542af5d23237562be1e817652bcd78549fafcb1a9db90d05be057efb6a8",
    }
    for path in TEMPLATES.iterdir():
        assert path.read_bytes() == (TEMPLATES.parents[1] / "Mau file MOP Manual" / path.name).read_bytes()
        assert hashlib.sha256(path.read_bytes()).hexdigest() == hashes[path.name]


def test_checklist_values_and_cell_evidence():
    result = parse_document(TEMPLATES / "Form file Checklist.xlsx", "CHECKLIST")
    assert len(result["records"]) == 2
    first = result["records"][0]
    assert first["node"] == "PC máy công ty"
    assert first["command"] == "ping 10.240.175.156"
    assert first["source_refs"]["command"] == "Sheet1!C2"
    assert first["expected"].startswith("Ping thành công trước và sau")
    assert first["actual"] == ""
    assert first["status"] == "NOT_RUN"


def test_formtest_all_fields_and_placeholders():
    result = parse_document(TEMPLATES / "Form file Formtest.xlsx", "FORM_TEST")
    assert len(result["records"]) == 4
    first = result["records"][0]
    assert (first["system"], first["case"], first["repeat_count"], first["interval_minutes"]) == ("RECHARGE ME", "SMS", "5", "1")
    assert first["expected"] == "- Lấy Mật Khẩu thành công"
    assert first["expected_source"] == "Sheet1!I8"
    assert first["actual_source"] == "Sheet1!J8"
    assert first["field_states"]["actual"] == "PLACEHOLDER"
    assert first["actual_state"] == "UNKNOWN"
    assert first["status"] == "NOT_RUN"
    assert first["test_phase"] == "UNKNOWN"
    assert result["records"][3]["system"] == "IPMS4"


def test_guide_parameter_relationship_and_approval_not_inferred():
    result = read_guide_docx(TEMPLATES / "Form file  GUIDE.docx")
    assert len(result["parameters"]) == 3
    actual = next(p for p in result["parameters"] if p["parameter"] == "IP_NEXT_HOP")
    assert actual["value"] == "10.210.46.105"
    assert "10.60.250.6" in actual["device"]
    assert actual["source_refs"]["value"] == "Table 1!R4C3"
    assert result["parameters"][0]["field_states"]["parameter"] == "PLACEHOLDER"
    assert result["content_status"] == "INCOMPLETE"
    assert next(f for f in result["guide_fields"] if f["label"] == "LĐP phê duyệt")["state"] == "EXTRACTED"


@pytest.mark.parametrize("name", ["empty.MOP.xlsx", "empty.Checklist.xlsx", "empty.Formtest.xlsx"])
def test_empty_named_workbook_is_not_ready(name):
    assert classify_artifact(name, bytes_of(openpyxl.Workbook())).support != "READY"


@pytest.mark.parametrize("name", ["broken.GUIDE.docx", "broken.MOP.xlsx"])
def test_corrupt_office_is_invalid(name):
    assert classify_artifact(name, b"not office").support == "INVALID"


def test_broken_docx_never_becomes_execution_step():
    with pytest.raises(ValueError):
        MOPParser().parse_docx(b"not office")


def test_checklist_reordered_columns_merged_nodes_and_arbitrary_filename():
    book = openpyxl.Workbook()
    sheet = book.active
    sheet.append(["Kết quả", "Node", "Kết quả mong muốn", "Lệnh"])
    sheet.append([None, "PE-01", "reachable", "ping 192.0.2.1"])
    sheet.append([None, None, "reachable", "ping 192.0.2.2"])
    sheet.merge_cells("B2:B3")
    content = bytes_of(book)
    assert classify_artifact("attachment.xlsx", content).purpose == "CHECKLIST"
    result = parse_tables(content)
    assert result["records"][1]["node"] == "PE-01"
    assert result["records"][1]["source_refs"]["node"] == "Sheet!B2"
    assert result["records"][1]["source_refs"]["command"] == "Sheet!D3"


def test_checklist_preserves_action_context_and_rejects_template_placeholders():
    book = openpyxl.Workbook()
    sheet = book.active
    sheet.append(["Node mạng", "Bước thực hiện", "Mô tả hành động", "Lệnh thực hiện",
                  "Kết quả mong muốn", "Thời gian thực hiện (Giây)", "Kết quả"])
    sheet.append(["PE-01", "Trước tác động", "Kiểm tra peer", "show bgp summary",
                  "Tất cả peer Established", 30, None])
    sheet.append([None, "Sau tác động", "Checklist sau_{Mô tả hành động}",
                  "Lệnh thực hiện", "Kết quả mong muốn", 10, None])
    sheet.merge_cells("A2:A3")
    records = parse_tables(bytes_of(book))["records"]
    assert records[0]["action"] == "Kiểm tra peer"
    assert records[0]["step"] == "Trước tác động"
    assert records[0]["duration_seconds"] == "30"
    assert records[0]["source_refs"]["action"] == "Sheet!C2"
    assert records[1]["source_refs"]["node"] == "Sheet!A2"
    assert records[1]["expected_state"] == "UNKNOWN"
    assert {"command", "expected"} <= set(records[1]["missing_fields"])
    assert records[1]["field_states"]["action"] == "PLACEHOLDER"


def test_duplicate_and_missing_columns_rejected():
    book = openpyxl.Workbook()
    book.active.append(["Node", "Lệnh", "Kết quả mong muốn", "Kết quả", "Lệnh"])
    assert classify_artifact("test.Checklist.xlsx", bytes_of(book)).support == "INVALID"
    book.active.delete_cols(3)
    assert classify_artifact("test.Checklist.xlsx", bytes_of(book)).support != "READY"


def test_unrecognized_nonempty_sheet_is_partial(tmp_path):
    book = openpyxl.load_workbook(TEMPLATES / "Form file Checklist.xlsx")
    book.create_sheet("Extra").append(["Unrecognized data"])
    path = tmp_path / "Checklist.xlsx"
    book.save(path)
    result = parse_document(path, "CHECKLIST")
    assert len(result["records"]) == 2
    assert result["extraction_status"] == "PARTIAL"
    assert any(f["code"] == "SHEET_NOT_PARSED" for f in result["findings"])


def test_legacy_formtest_uses_headers_not_fixed_positions(tmp_path):
    book = openpyxl.Workbook()
    book.active.append(["Case test", "Kết quả thực tế", "Cách test", "Kết quả mong muốn"])
    book.active.append(["SMS", "delivered", "Send SMS", "Delivered"])
    path = tmp_path / "legacy.xlsx"
    book.save(path)
    result = parse_tests(path)
    assert result["template_version"] == "legacy-form-test-v1"
    assert result["cases"][0]["actual_source"] == "Sheet!B2"
    assert result["cases"][0]["status"] == "UNVERIFIED"


def test_mop_keeps_all_sheets_and_excludes_placeholder_nodes():
    doc = parse_document(TEMPLATES / "Form file MOP.xlsx", "MOP")
    assert len(doc["sections"]) == 11
    assert {s["sheet"] for s in doc["sections"]} >= {"Tools", "Change Executors", "IP KPI checking"}
    assert "Node mạng 1" not in {n["name"] for n in doc["mop"]["nodes"]}
    assert doc["content_status"] == "INCOMPLETE"
    assert any(s["field_states"]["command"] == "PLACEHOLDER" for s in doc["mop"]["steps"])
    assert any(s["phase"] == "change" for s in doc["mop"]["steps"])
    shared = next(s for s in doc["mop"]["steps"] if s["source"] == "Check Before Change!E5")
    assert shared["field_states"]["node"] == "DECLARED_COMMON"
    assert not any(f["code"] == "INCOMPLETE_STEP" and f["source"] == shared["source"] for f in doc["findings"])


def test_intake_and_bo_share_template_records(tmp_path):
    folder = tmp_path / "CR_NORMAL_TEST"
    shutil.copytree(TEMPLATES, folder)
    intake = upload(folder)
    bo = load_bundle(folder)
    docs = {d["purpose"]: d for d in intake.metadata["documents"]}
    assert {r.status for r in intake.file_results} == {"PROCESSED"}
    assert all(r.extracted for r in intake.file_results)
    assert docs["MOP"]["mop"]["steps"] == bo["mops"][0]["steps"]
    assert docs["GUIDE"]["parameters"] == bo["guides"][0]["parameters"]
    for purpose in ("CHECKLIST", "FORM_TEST"):
        assert docs[purpose]["records"] == next(d for d in bo["tests"] if d["purpose"] == purpose)["records"]
    assert intake.metadata["cross_checks"] == bo["cross_checks"]
    assert not intake.ready_for_review_queue


@pytest.mark.parametrize("value,state", [("", "MISSING"), ("{Tên tham số}", "PLACEHOLDER"), ("Node mạng 2", "PLACEHOLDER"), ("Người test điền kết quả vào đây", "PLACEHOLDER"), ("OK/NOK", "PLACEHOLDER"), ("=A1", "UNEVALUATED_FORMULA"), ("N/A", "DECLARED_NOT_APPLICABLE"), ("NO CHECK", "EXTRACTED")])
def test_value_states(value, state):
    assert value_state(value) == state


@pytest.fixture
def filled_package(tmp_path):
    folder = tmp_path / "CR_NORMAL_FILLED"
    folder.mkdir()
    book = openpyxl.Workbook()
    book.active.title = "MOP info"
    book.active["E4"] = "TEST CONFIG"
    nodes = book.create_sheet("Affected Nodes")
    nodes["C3"], nodes["C4"] = "Tên node tác động", "PE-01 - 192.0.2.1"
    for name, action, command in (("Check Before Change", "Precheck", "show version"), ("Execute", "Cấu hình", "set interfaces ge-0/0/0 description TEST"), ("Check After Change", "Aftercheck", "show interfaces ge-0/0/0")):
        sheet = book.create_sheet(name)
        for col, label in enumerate(["STT", "Node mạng", "Bước thực hiện", "Mô tả hành động", "Lệnh thực hiện", "Kết quả mong muốn"], 1):
            sheet.cell(3, col, label)
        sheet["B4"], sheet["D4"], sheet["E4"], sheet["F4"] = "PE-01", action, command, "Healthy"
        if name == "Execute":
            sheet["K3"], sheet["L3"], sheet["M3"] = "Mô tả hành động", "Lệnh thực hiện", "Kết quả mong muốn"
            sheet["K4"], sheet["L4"], sheet["M4"] = "Rollback", "delete interfaces ge-0/0/0 description", "Restored"
    book.save(folder / "change.MOP.xlsx")
    book = openpyxl.Workbook()
    book.active.append(["Node", "Lệnh", "Kết quả mong muốn", "Kết quả"])
    book.active.append(["PE-01", "ping 192.0.2.1", "reachable", None])
    book.save(folder / "change.Checklist.xlsx")
    book = openpyxl.Workbook()
    book.active.append(["TT", "Hệ thống", "Chức năng cần test", "Mục đích", "Cách kiểm tra", "Điều kiện đảm bảo", "Số lần test", "Khoảng cách mỗi lần test (phút)", "Kết quả mong muốn", "Kết quả thực tế", "Đánh giá kết quả (OK/NOK)", "Thời điểm kiểm tra", "Ghi chú"])
    book.active.append([1, "Messaging", "SMS", "Delivery", "Send SMS", "Active subscription", 2, 1, "Delivered", None, None, None, None])
    book.save(folder / "change.Formtest.xlsx")
    tables = [
        [["Tham số", "Description", "Giá trị", "Thiết bị", "Cơ sở đầu vào", "Note"], ["INTERFACE", "Target interface", "ge-0/0/0", "PE-01", "Reviewed design", ""]],
        [["Các bước thực hiện", "Dịch vụ ảnh hưởng", "KPI kiểm tra", "Test case", "Nhân sự cross-check tại đơn vị", "LĐP phê duyệt"], ["Follow MOP", "Messaging", "Delivery", "SMS", "Reviewer", "Approver"]],
    ]
    xml = '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body>'
    for table in tables:
        xml += '<w:tbl>' + ''.join('<w:tr>' + ''.join('<w:tc><w:p><w:r><w:t>' + escape(value) + '</w:t></w:r></w:p></w:tc>' for value in row) + '</w:tr>' for row in table) + '</w:tbl>'
    xml += '</w:body></w:document>'
    with zipfile.ZipFile(folder / 'change.GUIDE.docx', 'w') as archive:
        archive.writestr('word/document.xml', xml)
    return folder


def test_filled_package_has_correct_phases_rollback_and_no_false_cross_check(filled_package):
    result = upload(filled_package)
    assert result.metadata["cross_checks"] == []
    assert result.package.missing_components == []
    assert all(doc["content_status"] == "REQUIRES_REVIEW" for doc in result.metadata["documents"])
    assert [p["phase"] for p in result.paired_commands] == ["PRE_CHECK", "EXECUTE", "POST_CHECK"]
    change = result.paired_commands[1]
    assert change["node"] == "PE-01"
    assert change["rollback_command"] == "delete interfaces ge-0/0/0 description"
    assert change["rollback_source_ref"] == "change.MOP.xlsx::Execute!L4"
    assert result.ready_for_review_queue is False


def test_scope_and_rollback_mismatches_have_source_evidence(filled_package):
    path = filled_package / "change.MOP.xlsx"
    book = openpyxl.load_workbook(path)
    book["Execute"]["L4"] = None
    book.save(path)
    path = filled_package / "change.Checklist.xlsx"
    book = openpyxl.load_workbook(path)
    book.active["A2"] = "PE-99"
    book.save(path)
    result = upload(filled_package)
    findings = result.metadata["cross_checks"]
    assert any(f["code"] == "ROLLBACK_REVIEW" and f["source"] == "change.MOP.xlsx::Execute!E4" for f in findings)
    assert any(f["code"] == "CHECKLIST_SCOPE_REVIEW" and f["source"] == "change.Checklist.xlsx::Sheet!A2" for f in findings)


def test_empty_table_is_not_processed(filled_package):
    path = filled_package / "change.Checklist.xlsx"
    book = openpyxl.load_workbook(path)
    book.active.delete_rows(2)
    book.save(path)
    result = upload(filled_package)
    file_result = next(r for r in result.file_results if r.filename.endswith('Checklist.xlsx'))
    assert file_result.status == "PARTIAL"
    assert file_result.extracted["checklist_rows"] == 0


@pytest.mark.parametrize("value", ["nan", "inf", "-1"])
def test_invalid_numeric_test_interval_is_flagged(filled_package, value):
    path = filled_package / "change.Formtest.xlsx"
    book = openpyxl.load_workbook(path)
    book.active["H2"] = value
    book.save(path)
    record = parse_document(path, "FORM_TEST")["records"][0]
    assert record["field_states"]["interval_minutes"] == "INVALID"
    assert "interval_minutes" in record["missing_fields"]
