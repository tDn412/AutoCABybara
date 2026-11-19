"""GĐ0 golden comparison set (docs/KE_HOACH_REFACTOR_AIOPS.md section 1/5): advisory.evaluation (and the
snapshot's parse_id, see scripts/golden_evaluation.py's evaluate_cr docstring) must not drift for the 29 CRs
scripts/golden_evaluation.py tracks (13 real CR_NORMAL_IP_* + 16 seeded-fault CR_BM_M*) while ENGINE_VERSION
and the evaluation code are unchanged. This runs the same --check logic as the script, in-process, so a
plain `pytest tests/` catches a regression without anyone remembering to run the script by hand. Skips
(does not fail) when the CR source data this needs is not present on this machine.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "scripts") not in sys.path:
    sys.path.insert(0, str(ROOT / "scripts"))
import golden_evaluation as ge  # noqa: E402


def _discover():
    try:
        return ge.all_crs(), None
    except ge.MissingSource as error:
        return {}, str(error)


_CRS, _DISCOVERY_ERROR = _discover()
_CR_IDS = sorted(_CRS) if _CRS else ["<no-cr-source-data>"]


@pytest.fixture(scope="module")
def manifest():
    if _DISCOVERY_ERROR:
        pytest.skip(f"CR source data not on disk: {_DISCOVERY_ERROR}")
    if not ge.MANIFEST.is_file():
        pytest.skip("no golden files yet -- run scripts/golden_evaluation.py --write")
    return json.loads(ge.MANIFEST.read_text(encoding="utf-8"))


def test_manifest_engine_version_matches(manifest):
    # If this fails, the golden set is stale: ENGINE_VERSION moved (AGENTS.md 4.6 -- findings, severities,
    # verdicts or parsing changed) since --write last ran. Review why before regenerating it.
    assert manifest["engine_version"] == ge.ENGINE_VERSION


def test_manifest_covers_all_29(manifest):
    assert manifest["cr_count"] == 29
    assert set(manifest["cr_ids"]) == set(_CRS)


def test_manifest_cr_ids_match_disk(manifest):
    # Catches a CR added/removed/renamed on disk or in truth.json without rerunning --write: the golden
    # set would otherwise silently stop covering (or start missing) a CR.
    assert manifest["cr_ids"] == sorted(_CRS)


def test_manifest_stages_match_script(manifest):
    # Catches STAGES (in scripts/golden_evaluation.py) changing without rerunning --write -- e.g. someone
    # adds UNIT_REVIEW/AI_REVIEW to the tracked stage list, which would silently start making LLM calls.
    assert manifest["stages"] == ge.STAGES


@pytest.mark.parametrize("cr_id", _CR_IDS)
def test_cr_evaluation_matches_golden(cr_id, tmp_path):
    if _DISCOVERY_ERROR:
        pytest.skip(f"CR source data not on disk: {_DISCOVERY_ERROR}")
    golden = ge.golden_path(cr_id)
    if not golden.is_file():
        pytest.skip(f"no golden file for {cr_id} yet -- run scripts/golden_evaluation.py --write")
    expected = json.loads(golden.read_text(encoding="utf-8"))
    evaluation, parse_id = ge.evaluate_cr(cr_id, _CRS[cr_id], tmp_path)
    assert ge.normalize(evaluation) == expected["evaluation"]
    assert parse_id == expected["parse_id"]


@pytest.mark.parametrize("cr_id", _CR_IDS[:1] + (_CR_IDS[13:14] if len(_CR_IDS) > 13 else []))
def test_parse_id_stable_across_runs(cr_id, tmp_path):
    """parse_id (app/compat/bo_canonical.py's digest of {source_revision, parsed}) must be a pure function of
    the CR's own files: re-running the same folder through a fresh throwaway repo twice, in two different
    temp directories (standing in for two different machines/checkouts), must produce the same digest. If
    this ever fails, something machine-dependent (an absolute path, a mtime, a cwd-relative value) leaked
    into `parsed` and golden_evaluation.py's parse_id golden would be unreliable."""
    if _DISCOVERY_ERROR:
        pytest.skip(f"CR source data not on disk: {_DISCOVERY_ERROR}")
    folder = _CRS[cr_id]
    _evaluation_a, parse_id_a = ge.evaluate_cr(cr_id, folder, tmp_path / "run-a")
    _evaluation_b, parse_id_b = ge.evaluate_cr(cr_id, folder, tmp_path / "run-b")
    assert parse_id_a == parse_id_b
