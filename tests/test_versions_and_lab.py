"""Explicit engine versions, and the topology lab behind AUTOCAB_LAB_ENABLED."""
import json
import os
import subprocess
import sys
from pathlib import Path

from app.advisor import versions

ROOT = Path(__file__).resolve().parents[1]


def test_engine_version_is_explicit_and_code_hash_is_audit_only(monkeypatch, tmp_path):
    current = versions.current_versions()
    assert current["engine"] == versions.ENGINE_VERSION
    assert versions.code_fingerprint() not in current.values()
    rules = tmp_path / "rules.json"
    rules.write_text('{"a": 1}')
    monkeypatch.setattr(versions, "RULES", rules)
    before = versions.current_versions()
    rules.write_text('{"a": 2}')                       # a rule data change still makes advisories stale
    assert versions.current_versions()["rules"] != before["rules"]
    assert versions.current_versions()["engine"] == before["engine"]


def test_advisory_records_the_code_fingerprint():
    from tests.test_advisor_api import snapshot
    from app.advisor.models import AdvisoryCreateRequest, BOSnapshot
    from app.advisor.service import AdvisorService
    snap = BOSnapshot.model_validate(snapshot())
    request = AdvisoryCreateRequest(snapshot_id=snap.snapshot_id, expected_source_revision=snap.source_revision, stages=["LINT"])
    result = AdvisorService().evaluate(snap, request, "hash")
    assert result.engine_code == versions.code_fingerprint()
    assert result.evaluation_versions["engine"] == versions.ENGINE_VERSION


def _routes(lab: str) -> dict:
    code = ("import json; from app.main import app; "
            "print(json.dumps({'paths': sorted({r.path for r in app.routes}), 'lab': __import__('app.main').main.LAB_ENABLED}))")
    env = {**os.environ, "AUTOCAB_LAB_ENABLED": lab}
    out = subprocess.run([sys.executable, "-c", code], cwd=ROOT, env=env, capture_output=True, text=True, check=True)
    return json.loads(out.stdout.strip().splitlines()[-1])


def test_lab_routes_can_be_switched_off_without_touching_cab_studio():
    on, off = _routes("true"), _routes("false")
    assert on["lab"] is True and off["lab"] is False
    lab_paths = {"/api/graph/reset", "/api/impact/analyze", "/api/review-queue", "/api/graphrag/query", "/api/v1/cr-packages/{package_id}"}
    assert lab_paths <= set(on["paths"]) and not lab_paths & set(off["paths"])
    for path in ("/api/crs", "/api/crs/{cr_id}", "/api/sync", "/api/shadow-report", "/api/overview", "/api/health/llm", "/cab/"):
        assert path in off["paths"]
