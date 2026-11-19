"""Prompt golden set (scripts/golden_evaluation.py --write-prompts/--check-prompts): the exact system/user
text every faked LLM call would have sent, for PROMPT_CRS run through the full production stage list
(PROMPT_STAGES). See golden_evaluation.py's "Prompt golden" section docstring for which entry points this
covers and which it deliberately does not (and why). Skips (does not fail) when the CR source data this
needs is not present on this machine.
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


@pytest.fixture(scope="module")
def manifest():
    if _DISCOVERY_ERROR:
        pytest.skip(f"CR source data not on disk: {_DISCOVERY_ERROR}")
    if not ge.PROMPT_MANIFEST.is_file():
        pytest.skip("no prompt golden files yet -- run scripts/golden_evaluation.py --write-prompts")
    return json.loads(ge.PROMPT_MANIFEST.read_text(encoding="utf-8"))


def test_prompt_manifest_engine_version_matches(manifest):
    assert manifest["engine_version"] == ge.ENGINE_VERSION


def test_prompt_manifest_cr_ids_match_script(manifest):
    # Catches PROMPT_CRS changing without rerunning --write-prompts.
    assert manifest["cr_ids"] == ge.PROMPT_CRS


def test_prompt_manifest_stages_match_script(manifest):
    # Catches PROMPT_STAGES changing (e.g. someone adds back the "LLM" phase-labelling stage) without
    # rerunning --write-prompts.
    assert manifest["stages"] == ge.PROMPT_STAGES


@pytest.mark.parametrize("cr_id", ge.PROMPT_CRS)
def test_cr_prompts_match_golden(cr_id, tmp_path):
    if _DISCOVERY_ERROR:
        pytest.skip(f"CR source data not on disk: {_DISCOVERY_ERROR}")
    if cr_id not in _CRS:
        pytest.skip(f"{cr_id} not found in either CR set on this machine")
    golden = ge.prompt_path(cr_id)
    if not golden.is_file():
        pytest.skip(f"no prompt golden file for {cr_id} yet -- run scripts/golden_evaluation.py --write-prompts")
    expected = json.loads(golden.read_text(encoding="utf-8"))
    recorder = ge.PromptRecorder()
    with ge._llm_faked(recorder):
        actual = ge.capture_prompts(cr_id, _CRS[cr_id], tmp_path, recorder)
    assert actual == expected


@pytest.mark.parametrize("cr_id", ge.PROMPT_CRS[:1])
def test_prompts_stable_across_runs(cr_id, tmp_path):
    """The recorded prompts must be a pure function of the CR's files and PROMPT_STAGES: running the same
    CR through capture_prompts twice, in two different temp directories, must record the same (sorted) list.
    If this ever fails, something nondeterministic (thread completion order, a timestamp, dict ordering)
    leaked into a prompt and the golden file would be flaky."""
    if _DISCOVERY_ERROR:
        pytest.skip(f"CR source data not on disk: {_DISCOVERY_ERROR}")
    if cr_id not in _CRS:
        pytest.skip(f"{cr_id} not found in either CR set on this machine")
    folder = _CRS[cr_id]
    recorder = ge.PromptRecorder()
    with ge._llm_faked(recorder):
        calls_a = ge.capture_prompts(cr_id, folder, tmp_path / "run-a", recorder)
        calls_b = ge.capture_prompts(cr_id, folder, tmp_path / "run-b", recorder)
    assert calls_a == calls_b


def test_no_real_network_call(tmp_path):
    """Proves --write-prompts/--check-prompts make zero real network calls: with every LLM entry point faked,
    _llm_faked also blocks socket.socket.connect, so if some caller was missed this fails loudly here instead
    of silently reaching the real LLM gateway."""
    if _DISCOVERY_ERROR:
        pytest.skip(f"CR source data not on disk: {_DISCOVERY_ERROR}")
    cr_id = ge.PROMPT_CRS[0]
    if cr_id not in _CRS:
        pytest.skip(f"{cr_id} not found in either CR set on this machine")
    recorder = ge.PromptRecorder()
    with ge._llm_faked(recorder):
        calls = ge.capture_prompts(cr_id, _CRS[cr_id], tmp_path, recorder)
    assert calls  # the fakes were actually exercised, not skipped entirely
