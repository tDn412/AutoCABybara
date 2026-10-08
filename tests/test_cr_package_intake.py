from __future__ import annotations

import base64
import io
from pathlib import Path

import openpyxl
import pytest
from fastapi.testclient import TestClient

from app.intake.models import CRPackageCreateRequest
from app.intake.service import CRPackageService, IntakeValidationError
from app.main import app


def _workbook_bytes() -> bytes:
    workbook = openpyxl.Workbook()
    workbook.active.title = "MOP info"
    execute = workbook.create_sheet("Execute")
    affected = workbook.create_sheet("Affected Nodes")
    affected.cell(3, 3, "Tên node tác động")
    affected.cell(4, 3, "PE-01 - 192.0.2.1")
    for sheet in (execute, workbook.create_sheet("Check Before Change"), workbook.create_sheet("Check After Change")):
        for col, value in enumerate(["STT", "Node mạng", "Bước thực hiện", "Mô tả hành động", "Lệnh thực hiện", "Kết quả mong muốn"], 1):
            sheet.cell(3, col, value)
        sheet.cell(4, 2, "PE-01")
        sheet.cell(4, 4, "Precheck")
        sheet.cell(4, 5, "show version")
        sheet.cell(4, 6, "Version available")
    buffer = io.BytesIO()
    workbook.save(buffer)
    return buffer.getvalue()


@pytest.fixture(autouse=True)
def no_external_llm(monkeypatch):
    monkeypatch.setenv("LLM_API_KEY", "")


def _request(path: str = "CR_NORMAL_123/MOP.xlsx") -> CRPackageCreateRequest:
    content = _workbook_bytes()
    return CRPackageCreateRequest.model_validate({
        "package_name": "CR_NORMAL_123",
        "files": [{
            "relative_path": path,
            "filename": Path(path).name,
            "size_bytes": len(content),
            "content_base64": base64.b64encode(content).decode(),
        }],
    })


def test_package_classifies_structured_workbook_and_processes() -> None:
    service = CRPackageService()
    package = service.create(_request())
    assert package.inferred_cr_id == "CR_NORMAL_123"
    assert package.artifacts[0].purpose == "MOP"
    assert package.artifacts[0].support_status == "READY"
    result = service.process(package.package_id)
    assert result is not None
    assert result.package.status == "REQUIRES_REVIEW"
    assert result.file_results[0].status == "PROCESSED"
    assert not result.ready_for_review_queue
    assert "Master Graph" in result.review_blockers[-1]


def test_processed_package_remains_listed_after_service_restart(tmp_path: Path) -> None:
    processed_path = tmp_path / "processed_cr_packages.json"
    service = CRPackageService(processed_path)
    package = service.create(_request())
    result = service.process(package.package_id)

    assert result is not None
    restarted = CRPackageService(processed_path)
    restored = restarted.list()
    assert len(restored) == 1
    assert restored[0].package_id == package.package_id
    assert restored[0].inferred_cr_id == "CR_NORMAL_123"
    assert restored[0].status == "REQUIRES_REVIEW"
    assert restarted.get(package.package_id) == restored[0]
    assert restarted.get("nonexistent-package") is None


def test_package_rejects_path_traversal() -> None:
    service = CRPackageService()
    with pytest.raises(IntakeValidationError, match="không an toàn"):
        service.create(_request("../MOP.xlsx"))


def test_unsupported_archive_is_reported_not_parsed() -> None:
    content = b"7z-placeholder"
    request = CRPackageCreateRequest.model_validate({
        "package_name": "CR archive",
        "files": [{
            "relative_path": "CR/archive.7z", "filename": "archive.7z",
            "size_bytes": len(content), "content_base64": base64.b64encode(content).decode(),
        }],
    })
    package = CRPackageService().create(request)
    assert package.artifacts[0].support_status == "UNSUPPORTED"
    assert package.counts["UNSUPPORTED"] == 1


def test_api_create_get_and_process_without_starting_lifespan(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from app.api.cr_packages import package_service

    monkeypatch.setattr(package_service, "_processed_path", tmp_path / "processed_cr_packages.json")
    client = TestClient(app)
    response = client.post("/api/v1/cr-packages", json=_request().model_dump())
    assert response.status_code == 201
    package_id = response.json()["package_id"]
    assert client.get(f"/api/v1/cr-packages/{package_id}").status_code == 200
    processed = client.post(f"/api/v1/cr-packages/{package_id}/process")
    assert processed.status_code == 200
    assert processed.json()["provenance"]["schema_version"] == "2.0"


def test_real_manual_corpus_has_nine_cr_directories_when_present() -> None:
    corpus = Path("BO_IP/CR Manual")
    if not corpus.exists():
        pytest.skip("Real BO_IP corpus is not available")
    directories = [path for path in corpus.iterdir() if path.is_dir()]
    assert len(directories) == 9
