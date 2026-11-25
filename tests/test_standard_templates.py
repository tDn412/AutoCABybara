from __future__ import annotations

from pathlib import Path
import pytest

from app.intake.classifier import classify_artifact
from app.intake.models import ArtifactPurpose, ArtifactSupport
from app.compat.bo_parser import parse_mop


TEMPLATES_DIR = Path(__file__).resolve().parents[1] / "templates" / "cr_package_manual"


def test_standard_templates_exist():
    assert TEMPLATES_DIR.exists(), f"Templates directory not found: {TEMPLATES_DIR}"
    files = {p.name for p in TEMPLATES_DIR.iterdir() if p.is_file()}
    assert any("mop.xlsx" in f.lower() for f in files), "Form file MOP.xlsx missing"
    assert any("guide.docx" in f.lower() for f in files), "Form file GUIDE.docx missing"
    assert any("checklist.xlsx" in f.lower() for f in files), "Form file Checklist.xlsx missing"
    assert any("formtest.xlsx" in f.lower() for f in files), "Form file Formtest.xlsx missing"


def test_standard_templates_classification_all_ready():
    expected = {
        "Form file MOP.xlsx": (ArtifactPurpose.MOP, "mop-xlsx-v1"),
        "Form file  GUIDE.docx": (ArtifactPurpose.GUIDE, "mop-docx-v1"),
        "Form file Checklist.xlsx": (ArtifactPurpose.CHECKLIST, "xlsx-checklist-v1"),
        "Form file Formtest.xlsx": (ArtifactPurpose.FORM_TEST, "xlsx-form-test-v1"),
    }
    for path in TEMPLATES_DIR.iterdir():
        if not path.is_file() or path.name.startswith("."):
            continue
        classification = classify_artifact(path.name, path.read_bytes())
        assert classification.support == ArtifactSupport.READY, (
            f"File {path.name} was not READY: {classification.reasons}"
        )
        assert (classification.purpose, classification.parser) == expected[path.name]


def test_mop_template_parses_without_errors():
    mop_files = [p for p in TEMPLATES_DIR.iterdir() if "mop.xlsx" in p.name.lower()]
    assert len(mop_files) >= 1
    result = parse_mop(mop_files[0])
    assert result["artifact_uid"].startswith("artifact-")
    assert len(result["sheets"]) == 11
    assert len(result["declared_nodes"]) == 7
    assert "HLC9106LEA58" in {node["name"] for node in result["declared_nodes"]}
    # The unfilled template is readable, but must retain its incomplete findings.
    assert any(finding["code"] == "INCOMPLETE_STEP" for finding in result["findings"])


def test_node_sheet_title_and_hint_row_are_not_nodes_and_mop_code_follows_its_header(tmp_path):
    """Real MOPs title the node sheet "1.2. Node mạng ảnh hưởng", add a hint row under the header and
    put the MOP name under "Tên MOP" without a "Mã MOP" column."""
    import openpyxl
    source = next(p for p in TEMPLATES_DIR.iterdir() if "mop.xlsx" in p.name.lower())
    book = openpyxl.load_workbook(source)
    nodes = next(s for s in book if s.title.strip().lower() == "affected nodes")
    nodes["A1"] = "1.2. Node mạng ảnh hưởng"
    nodes["C4"] = "Tên node mạng/IP node mạng/Đường dẫn vào 1 phần mềm"
    info = book["MOP info"]
    info["E3"], info["E4"] = None, None
    info["F4"] = "VNM.BO.TEST.CODE FROM TEN MOP"
    target = tmp_path / "MOP.xlsx"
    book.save(target)
    result = parse_mop(target)
    names = [node["name"] for node in result["declared_nodes"]]
    assert len(names) == 6 and "HLC9206FPR01" in names
    assert not any(name.isdigit() or "node" in name.lower() or name.upper().startswith(("STT", "DANH SÁCH")) for name in names)
    assert result["mop_code"] == "VNM.BO.TEST.CODE FROM TEN MOP"
