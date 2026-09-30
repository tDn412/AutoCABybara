from __future__ import annotations

from pathlib import Path
import pytest

from app.intake.classifier import classify_artifact
from app.intake.models import ArtifactPurpose, ArtifactSupport
from app.compat.bo_parser import parse_mop


TEMPLATES_DIR = Path(__file__).resolve().parents[2] / "templates" / "cr_package_manual"


def test_standard_templates_exist():
    assert TEMPLATES_DIR.exists(), f"Templates directory not found: {TEMPLATES_DIR}"
    files = {p.name for p in TEMPLATES_DIR.iterdir() if p.is_file()}
    assert any("mop.xlsx" in f.lower() for f in files), "Form file MOP.xlsx missing"
    assert any("guide.docx" in f.lower() for f in files), "Form file GUIDE.docx missing"
    assert any("checklist.xlsx" in f.lower() for f in files), "Form file Checklist.xlsx missing"
    assert any("formtest.xlsx" in f.lower() for f in files), "Form file Formtest.xlsx missing"


def test_standard_templates_classification_all_ready():
    for path in TEMPLATES_DIR.iterdir():
        if not path.is_file() or path.name.startswith("."):
            continue
        classification = classify_artifact(path.name, path.read_bytes())
        assert classification.support == ArtifactSupport.READY, (
            f"File {path.name} was not READY: {classification.reasons}"
        )
        assert classification.parser is not None, f"Parser missing for {path.name}"


def test_mop_template_parses_without_errors():
    mop_files = [p for p in TEMPLATES_DIR.iterdir() if "mop.xlsx" in p.name.lower()]
    assert len(mop_files) >= 1
    result = parse_mop(mop_files[0])
    assert result["artifact_uid"].startswith("artifact-")
    assert not result.get("errors"), f"Unexpected parse errors: {result.get('errors')}"
