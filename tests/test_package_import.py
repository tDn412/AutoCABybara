"""Browser import of a CR package folder: MOP mandatory, reuses load_bundle."""
from __future__ import annotations

import base64
import io
from pathlib import Path

import docx
import openpyxl
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.advisor.store import AdvisorStore
from app.cr.repository import CRRepository
from app.storage.artifact_store import ArtifactStore
from app.api import cab_common, cab_compat
from app.api.cab_compat import router as cab_compat_router
from app.api.cab_import import router as cab_import_router

HEADERS = {"Host": "127.0.0.1:8000", "Origin": "http://127.0.0.1:8000", "X-CAB-Demo": "1"}


def mop_bytes(command: str = "set interfaces ge-0/0/0 description TEST") -> bytes:
    book = openpyxl.Workbook()
    book.active.title = "MOP info"
    book.active["E4"] = "TEST CONFIG"
    nodes = book.create_sheet("Affected Nodes")
    nodes["C3"], nodes["C4"] = "Tên node tác động", "PE-01 - 192.0.2.1"
    for name, action, cmd in (("Check Before Change", "Precheck", "show version"), ("Execute", "Cấu hình", command), ("Check After Change", "Aftercheck", "show interfaces ge-0/0/0")):
        sheet = book.create_sheet(name)
        for col, label in enumerate(["STT", "Node mạng", "Bước thực hiện", "Mô tả hành động", "Lệnh thực hiện", "Kết quả mong muốn"], 1):
            sheet.cell(3, col, label)
        sheet["B4"], sheet["D4"], sheet["E4"], sheet["F4"] = "PE-01", action, cmd, "Healthy"
    out = io.BytesIO()
    book.save(out)
    return out.getvalue()


def checklist_bytes() -> bytes:
    book = openpyxl.Workbook()
    book.active.append(["Node", "Lệnh", "Kết quả mong muốn", "Kết quả"])
    book.active.append(["PE-01", "ping 192.0.2.1", "reachable", None])
    out = io.BytesIO()
    book.save(out)
    return out.getvalue()


def guide_bytes() -> bytes:
    document = docx.Document()
    document.add_paragraph("Hướng dẫn thực hiện thay đổi")
    out = io.BytesIO()
    document.save(out)
    return out.getvalue()


def upload(path: str, content: bytes) -> dict:
    return {"path": path, "content": base64.b64encode(content).decode()}


def folder(**named: bytes) -> list[dict]:
    return [upload(f"CR_X/{name}", content) for name, content in named.items()]


@pytest.fixture
def client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> TestClient:
    data_dir = tmp_path / "cab"
    (data_dir / "uploads").mkdir(parents=True)
    workspace = tmp_path / "ws"
    workspace.mkdir()
    monkeypatch.setattr(cab_common, "_DATA_DIR", data_dir)
    monkeypatch.setenv("AUTOCAB_WORKSPACE", str(workspace))
    app = FastAPI()
    app.include_router(cab_compat_router)
    app.include_router(cab_import_router)
    app.state.advisor_store = AdvisorStore(tmp_path / "advisor.db")
    app.state.cr_repository = CRRepository(tmp_path / "autocab.db")
    app.state.artifact_store = ArtifactStore(tmp_path / "artifacts")
    return TestClient(app, headers=HEADERS)


def test_inspect_assigns_roles_and_ignores_unsupported(client: TestClient) -> None:
    files = folder(**{"change.MOP.xlsx": mop_bytes(), "change.Checklist.xlsx": checklist_bytes(), "change.GUIDE.docx": guide_bytes(), "notes.txt": b"x"})
    files.append(upload("CR_X/sub/inner.xlsx", mop_bytes()))
    body = client.post("/api/import/inspect", json={"files": files}).json()
    assert body["ok"] is True and body["errors"] == []
    roles = {f["filename"]: (f["role"], f["status"]) for f in body["files"]}
    assert roles["change.MOP.xlsx"] == ("mop", "ACCEPTED")
    assert roles["change.Checklist.xlsx"] == ("test", "ACCEPTED")
    assert roles["change.GUIDE.docx"] == ("guide", "ACCEPTED")
    assert roles["notes.txt"] == (None, "IGNORED")
    assert roles["inner.xlsx"] == (None, "IGNORED")  # sub-folder files are not read


def test_package_without_mop_is_rejected(client: TestClient) -> None:
    files = folder(**{"change.Checklist.xlsx": checklist_bytes(), "change.GUIDE.docx": guide_bytes()})
    inspect = client.post("/api/import/inspect", json={"files": files}).json()
    assert inspect["ok"] is False and "MOP" in inspect["errors"][0]
    response = client.post("/api/import/package", json={"files": files, "title": "No MOP"})
    assert response.status_code == 400 and "MOP" in response.json()["detail"]
    assert client.get("/api/crs").json() == []  # nothing was stored


def test_import_creates_cr_with_bo_entered_metadata(client: TestClient) -> None:
    files = folder(**{"change.MOP.xlsx": mop_bytes(), "change.Checklist.xlsx": checklist_bytes()})
    response = client.post("/api/import/package", json={
        "files": files, "code": "GNOC123", "title": "Đổi cấu hình PE-01",
        "creator": "namnv80", "cab_user": "tund41", "unit": "BOIP"})
    assert response.status_code == 201
    assert response.json() == {"id": "CR_PKG_GNOC123", "status": "CREATED"}

    row = next(c for c in client.get("/api/crs").json() if c["id"] == "CR_PKG_GNOC123")
    assert (row["title"], row["creator"], row["cab_user"], row["unit"]) == ("Đổi cấu hình PE-01", "namnv80", "tund41", "BOIP")
    assert row["origin"] == "LOCAL_FOLDER"

    detail = client.get("/api/crs/CR_PKG_GNOC123")
    assert detail.status_code == 200
    roles = {a["filename"]: a["role"] for a in detail.json()["mop"].get("attachments", [])} or {}
    assert roles.get("change.MOP.xlsx", "mop") == "mop"


def test_sync_keeps_entered_metadata(client: TestClient) -> None:
    files = folder(**{"change.MOP.xlsx": mop_bytes()})
    client.post("/api/import/package", json={"files": files, "code": "KEEP", "title": "Tên do BO nhập", "creator": "namnv80"})
    client.post("/api/sync")
    row = next(c for c in client.get("/api/crs").json() if c["id"] == "CR_PKG_KEEP")
    assert row["title"] == "Tên do BO nhập" and row["creator"] == "namnv80"


def test_reimport_same_code_replaces_package_and_changes_revision(client: TestClient) -> None:
    payload = {"code": "REV", "title": "T"}
    original = mop_bytes()  # built once: openpyxl stamps the current time into the file
    first = client.post("/api/import/package", json={**payload, "files": folder(**{"a.MOP.xlsx": original})}).json()
    same = client.post("/api/import/package", json={**payload, "files": folder(**{"a.MOP.xlsx": original})}).json()
    fixed = client.post("/api/import/package", json={**payload, "files": folder(**{"a.MOP.xlsx": mop_bytes("set system host-name FIXED")})}).json()
    assert first["status"] == "CREATED"
    assert same["status"] == "UNCHANGED" and same["id"] == first["id"]
    assert fixed["status"] == "UPDATED" and fixed["id"] == first["id"]
    assert len([c for c in client.get("/api/crs").json() if c["id"] == first["id"]]) == 1


def test_same_files_without_code_get_a_stable_id(client: TestClient) -> None:
    files = folder(**{"a.MOP.xlsx": mop_bytes()})
    one = client.post("/api/import/package", json={"files": files}).json()
    two = client.post("/api/import/package", json={"files": files}).json()
    assert one["id"] == two["id"] and one["id"].startswith("CR_PKG_")
    assert two["status"] == "UNCHANGED"


@pytest.mark.parametrize("code", ["../etc", "a b", "x/y", "é", "A" * 41])
def test_invalid_cr_code_is_rejected(client: TestClient, code: str) -> None:
    response = client.post("/api/import/package", json={"files": folder(**{"a.MOP.xlsx": mop_bytes()}), "code": code})
    assert response.status_code in (400, 422)


def test_duplicate_names_and_traversal_are_not_accepted(client: TestClient) -> None:
    files = [upload("CR_X/a.MOP.xlsx", mop_bytes()), upload("CR_X/A.mop.xlsx", mop_bytes()), upload("../../evil.xlsx", mop_bytes())]
    body = client.post("/api/import/inspect", json={"files": files}).json()
    assert body["ok"] is False and any("Trùng tên" in e for e in body["errors"])
    evil = next(f for f in body["files"] if f["filename"] == "evil.xlsx")
    assert evil["status"] == "IGNORED"


def test_corrupt_office_file_is_rejected_not_crashing(client: TestClient) -> None:
    files = folder(**{"change.MOP.xlsx": mop_bytes(), "broken.xlsx": b"not a zip"})
    body = client.post("/api/import/inspect", json={"files": files}).json()
    assert body["ok"] is False
    assert next(f for f in body["files"] if f["filename"] == "broken.xlsx")["status"] == "REJECTED"


def test_import_requires_local_portal_headers(client: TestClient) -> None:
    files = folder(**{"a.MOP.xlsx": mop_bytes()})
    response = client.post("/api/import/package", json={"files": files}, headers={"X-CAB-Demo": "0"})
    assert response.status_code == 403


def test_unrecognized_guide_is_rejected_with_a_message(client: TestClient) -> None:
    files = folder(**{"change.MOP.xlsx": mop_bytes(), "change.GUIDE.docx": guide_bytes()})
    response = client.post("/api/import/package", json={"files": files, "code": "BADGUIDE"})
    assert response.status_code == 400 and "GUIDE" in response.json()["detail"]
    assert client.get("/api/crs").json() == []


TEMPLATES = Path(__file__).resolve().parents[2] / "templates/cr_package_manual"


@pytest.mark.skipif(not TEMPLATES.is_dir(), reason="manual CR templates live outside this repo")
def test_full_four_file_template_package_imports(client: TestClient) -> None:
    files = [upload(f"CR_X/{p.name}", p.read_bytes()) for p in sorted(TEMPLATES.glob("*")) if p.suffix in (".xlsx", ".docx")]
    inspect = client.post("/api/import/inspect", json={"files": files}).json()
    assert inspect["ok"] is True
    assert sorted({f["role"] for f in inspect["files"]}) == ["guide", "mop", "test"]
    response = client.post("/api/import/package", json={"files": files, "code": "TPL", "title": "Template"})
    assert response.status_code == 201, response.text
    detail = client.get("/api/crs/CR_PKG_TPL").json()
    assert len(detail["guides"]) == 1 and len(detail["tests"]) == 2
