"""The sample CAB cases must produce the outcome each one was designed to demonstrate."""
from __future__ import annotations

import pytest

from app.advisor.models import AdvisoryCreateRequest, BOSnapshot
from app.advisor.service import AdvisorService, canonical_hash
from app.compat.bo_canonical import build_snapshot
from app.cr.repository import CRRepository
from app.samples.cab_cases import CASES, make_bundle, seed

BY_ID = {case.cr_id: case for case in CASES}


@pytest.fixture(scope="module")
def results(tmp_path_factory):
    repo = CRRepository(tmp_path_factory.mktemp("cases") / "autocab.db")
    seed(repo)
    out = {}
    for case in CASES:
        snap = repo.get_latest_snapshot(case.cr_id)
        snapshot = BOSnapshot.model_validate_json(snap["payload"])
        review = repo.read_review(snapshot.snapshot_id)
        request = AdvisoryCreateRequest(
            snapshot_id=snapshot.snapshot_id, expected_source_revision=snapshot.source_revision,
            review_revision=review["revision"], confirmed_fields=review["fields"], step_corrections=review["steps"],
            topology=review["topology"], confirmed_effects=review["effects"], coordination=review["coordination"],
            stages=["LINT", "CAB_RULES", "IMPACT"])
        out[case.cr_id] = AdvisorService().evaluate(snapshot, request, canonical_hash(request.model_dump(mode="json")))
    return out


def failed_groups(result):
    return sorted(g["group"] for g in result.cab_evaluation["groups"] if g["status"] == "FAIL")


def codes(result):
    return {f.code for f in result.findings}


def test_seed_is_idempotent_and_complete(tmp_path):
    repo = CRRepository(tmp_path / "a.db")
    assert len(seed(repo)) == len(CASES) == len(seed(repo))
    assert {c["cr_id"] for c in repo.list_crs()} == set(BY_ID)


@pytest.mark.parametrize("case", [c for c in CASES if "rules" in c.expect and "FAIL" in c.expect["rules"]], ids=lambda c: c.cr_id)
def test_rule_groups_that_must_fail(case, results):
    assert failed_groups(results[case.cr_id]) == sorted(case.expect["rules"]["FAIL"])


def test_all_unconfirmed_is_not_evaluable_never_pass(results):
    groups = results["CR_CASE_16_NO_CONFIRMED"].cab_evaluation["groups"]
    # Only the CR scope (IP) is known: IT-only groups are ruled out, nothing is passed, the rest asks the BO.
    status = {g["group"]: g["status"] for g in groups}
    assert {k for k, v in status.items() if v == "NOT_APPLICABLE"} == {"ROLLBACK", "OCS_CHECKLIST"}
    assert all(v == "NOT_EVALUABLE" for k, v in status.items() if k not in {"ROLLBACK", "OCS_CHECKLIST"})
    assert all(g["questions"] for g in groups if g["status"] == "NOT_EVALUABLE")
    assert results["CR_CASE_16_NO_CONFIRMED"].status == "PARTIAL"


def test_dangerous_commands_are_flagged(results):
    assert set(BY_ID["CR_CASE_07_DANGEROUS"].expect["lint_codes"]) <= codes(results["CR_CASE_07_DANGEROUS"])
    assert "RISK-BROAD-SCOPE" in codes(results["CR_CASE_19_BROAD_SCOPE"])
    assert not {"RISK-NO-ISOLATION", "RISK-WRITE-IN-CHECK", "RISK-DESTRUCTIVE"} & codes(results["CR_CASE_01_OK"])


def test_missing_rollback_is_reported(results):
    ok = {f.id for f in results["CR_CASE_01_OK"].findings if f.code == "ROLLBACK_FEASIBILITY"}
    bad = {f.id for f in results["CR_CASE_08_NO_ROLLBACK"].findings if f.code == "ROLLBACK_FEASIBILITY"}
    assert bad and not ok


@pytest.mark.parametrize("a,b", [("CR_CASE_11_OVERLAP_A", "CR_CASE_12_OVERLAP_B")])
def test_overlap_is_reported_on_both_sides(a, b, results):
    assert [c["cr_id"] for c in results[a].coordination_evaluation["conflicts"]] == [b]
    assert [c["cr_id"] for c in results[b].coordination_evaluation["conflicts"]] == [a]


def test_non_overlapping_and_shared_dependency(results):
    assert results["CR_CASE_01_OK"].coordination_evaluation["conflicts"] == []
    shared = results["CR_CASE_13_SHARED_DEP"].coordination_evaluation["conflicts"]
    assert shared and shared[0]["cr_id"] == "CR_CASE_OTHER_PE" and shared[0]["shared_dependencies"]


def test_ok_case_has_no_violations_and_ha_cases_show_downstream_impact(results):
    ok = results["CR_CASE_01_OK"]
    assert failed_groups(ok) == [] and not [f for f in ok.findings if f.origin == "AUTOCAB_CAB"]
    for cr_id in ("CR_CASE_05_HA_BOTH", "CR_CASE_06_HA_OK", "CR_CASE_17_IT_OK", "CR_CASE_18_IT_SINGLE_REPLICA"):
        assert any(i["paths"] for i in results[cr_id].impact_evaluation), cr_id


def test_unresolved_or_ambiguous_targets_never_claim_no_impact(results):
    unknown = results["CR_CASE_14_UNKNOWN_NODE"].impact_evaluation
    assert unknown and all(i["status"] == "UNKNOWN" and not i["paths"] for i in unknown)
    amb = [i for i in results["CR_CASE_15_AMBIGUOUS"].impact_evaluation if i["effect"] == "NODE_UNAVAILABLE"]
    assert amb and amb[0]["resolution"]["status"] == "AMBIGUOUS"


def test_sample_folders_parse_and_flag_the_bad_one():
    from pathlib import Path
    from app.compat.bo_bundles import load_bundle
    from app.mop.command_risk import assess_steps
    root = Path(__file__).resolve().parents[1] / "cab-assistant"
    ok = load_bundle(root / "CR_CASE_FOLDER_OK_01")["mop"]["steps"]
    bad = load_bundle(root / "CR_CASE_FOLDER_FAIL_02")["mop"]["steps"]
    assert {s["phase"] for s in ok} == {"before", "change", "after", "rollback"}
    assert assess_steps(ok) == []
    assert {f.code for f in assess_steps(bad)} == {"RISK-WRITE-IN-CHECK", "RISK-NO-ISOLATION"}
    assert not [s for s in bad if s["phase"] == "rollback"]


def test_parsed_fixture_cr_opens_in_cab_studio_detail(tmp_path, monkeypatch):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from app.advisor.store import AdvisorStore
    from app.api import cab_common, cab_compat
    from app.storage.artifact_store import ArtifactStore
    monkeypatch.setattr(cab_common, "_DATA_DIR", tmp_path / "cab")
    (tmp_path / "cab" / "uploads").mkdir(parents=True)
    app = FastAPI()
    app.include_router(cab_compat.router)
    app.state.cr_repository = CRRepository(tmp_path / "a.db")
    app.state.advisor_store = AdvisorStore(tmp_path / "adv.db")
    app.state.artifact_store = ArtifactStore(tmp_path / "art")
    seed(app.state.cr_repository)
    client = TestClient(app, headers={"Host": "127.0.0.1:8000"})
    detail = client.get("/api/crs/CR_CASE_05_HA_BOTH")
    assert detail.status_code == 200
    body = detail.json()
    assert len(body["mop"]["steps"]) == 7
    assert body["autocab"]["review"]["fields"]["is_active_standby_pair"]["value"] is True
    assert body["autocab"]["review"]["topology"]["version"] == "mock-2026-10-13"


# ---- LLM opinion ------------------------------------------------------------

def test_llm_opinion_drops_issues_whose_quote_is_not_in_the_cr():
    from app.advisor.decision_opinion import validate
    source = "Execute!E109: no ip route 10.136.0.0/16 Vlan56 10.207.245.65\nCheck After!E120: show ip route vrf OUTSIDE"
    raw = {"decision": "REJECT", "confidence": 0.8, "summary": "x", "reason_codes": ["INCOMPLETE_DOCS", "BOGUS"],
           "issues": [{"title": "Kiểm sai VRF", "severity": "MAJOR", "detail": "d", "evidence": "show ip route   vrf OUTSIDE"},
                      {"title": "Bịa", "severity": "BLOCKING", "detail": "d", "evidence": "reload device now"},
                      {"title": "Không có dẫn chứng", "detail": "d"}],
           "uncertainties": ["cần LLD"]}
    out = validate(raw, source)
    assert [i["title"] for i in out["issues"]] == ["Kiểm sai VRF"]
    assert out["dropped_unverified_issues"] == 2 and out["reason_codes"] == ["INCOMPLETE_DOCS"]
    with pytest.raises(ValueError):
        validate({"decision": "MAYBE"}, source)


def test_llm_opinion_approve_carries_no_reason_codes_and_provider_errors_do_not_raise(monkeypatch):
    import httpx
    from app.advisor import decision_opinion as d
    assert d.validate({"decision": "APPROVE", "reason_codes": ["OTHER"], "issues": []}, "abc")["reason_codes"] == []
    monkeypatch.setenv("LLM_MODEL_NAME", "m")
    monkeypatch.setenv("LLM_API_KEY", "k")
    client = httpx.Client(transport=httpx.MockTransport(lambda r: httpx.Response(400, json={})))
    result = d.ask("text", client=client)
    assert result["status"] == "FAILED" and result["opinion"] is None


def test_compare_scores_issue_coverage_against_reference():
    import json
    from pathlib import Path
    from app.advisor.decision_opinion import compare
    ref = json.loads((Path(__file__).parent / "fixtures" / "reference_opinions" / "CR_NORMAL_IP_20025594869.json").read_text(encoding="utf-8"))
    record = {"status": "COMPLETE", "reasons": [], "opinion": {
        "decision": "REJECT", "confidence": 0.9, "summary": "", "reason_codes": ["INCOMPLETE_DOCS", "OTHER"], "uncertainties": [],
        "dropped_unverified_issues": 0,
        "issues": [{"title": "Kiểm tra sau BYP03 dùng vrf OUTSIDE", "detail": "VRF_IPMS_CORE bị bỏ qua", "evidence": "vrf OUTSIDE", "severity": "MAJOR"},
                   {"title": "Bước đấu nối dây", "detail": "FT thực hiện đấu nối dây không rollback", "evidence": "# FT", "severity": "MINOR"},
                   {"title": "Lỗi chính tả", "detail": "", "evidence": "abc", "severity": "MINOR"}]}}
    out = compare(ref, record)
    assert out["decision_match"] is True and out["reason_codes"]["overlap"] == ["INCOMPLETE_DOCS"]
    assert out["issues_covered"] == ["after-check-wrong-vrf", "manual-cabling-step"] and "formtest-not-covering-prefix" in out["issues_missed"]
    assert out["llm_extra_issues"] == ["Lỗi chính tả"]
    assert compare(ref, {"status": "FAILED", "reasons": ["x"], "opinion": None})["comparable"] is False


def test_llm_opinion_endpoint_stores_result_and_records_no_decision(tmp_path, monkeypatch):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from app.advisor import decision_opinion
    from app.advisor.store import AdvisorStore
    from app.api import cab_common, cab_compat
    from app.storage.artifact_store import ArtifactStore
    monkeypatch.setattr(cab_common, "_DATA_DIR", tmp_path / "cab")
    (tmp_path / "cab" / "uploads").mkdir(parents=True)
    monkeypatch.setattr(decision_opinion, "ask", lambda text, **kw: {"status": "COMPLETE", "model": "m", "reasons": [], "opinion": {
        "decision": "REJECT", "confidence": 0.7, "summary": "s", "reason_codes": ["OTHER"], "issues": [], "uncertainties": [], "dropped_unverified_issues": 0}})
    app = FastAPI(); app.include_router(cab_compat.router)
    app.state.cr_repository = CRRepository(tmp_path / "a.db"); app.state.advisor_store = AdvisorStore(tmp_path / "adv.db")
    app.state.artifact_store = ArtifactStore(tmp_path / "art"); seed(app.state.cr_repository)
    client = TestClient(app, headers={"Host": "127.0.0.1:8000"})
    post = {"Origin": "http://127.0.0.1:8000", "X-CAB-Demo": "1"}
    assert client.post("/api/crs/CR_CASE_05_HA_BOTH/llm-opinion").status_code == 403
    saved = client.post("/api/crs/CR_CASE_05_HA_BOTH/llm-opinion", headers=post).json()
    assert saved["opinion"]["decision"] == "REJECT" and saved["prompt_version"] == decision_opinion.PROMPT_VERSION
    assert [o["id"] for o in client.get("/api/crs/CR_CASE_05_HA_BOTH/llm-opinion").json()] == [saved["id"]]
    assert app.state.cr_repository.list_decisions("CR_CASE_05_HA_BOTH") == []


def test_llm_opinion_normalises_decision_and_confidence_wording():
    from app.advisor.decision_opinion import validate
    out = validate({"decision": "Rejected", "confidence": "high", "issues": []}, "x")
    assert out["decision"] == "REJECT" and out["confidence"] == 0.85
    assert validate({"decision": "approved", "confidence": 0.3, "issues": []}, "x")["decision"] == "APPROVE"


def test_node_blocks_do_not_inherit_the_previous_blocks_action_label():
    """Real CR: the action column is filled only for the first node block; later nodes' writes must stay 'change'."""
    from pathlib import Path
    from app.compat.bo_bundles import load_bundle
    folder = Path(__file__).resolve().parents[1] / "cab-assistant" / "CR_NORMAL_IP_20025594869"
    if not folder.is_dir():
        pytest.skip("sample CR folder missing")
    execute = [s for s in load_bundle(folder)["mop"]["steps"] if s["source"].startswith("Execute!E")]
    writes_by_node = {}
    for step in execute:
        if step["phase"] == "change":
            writes_by_node.setdefault(step["node"].split(" - ")[0], []).append(step["command"])
    assert len(writes_by_node) == 10, writes_by_node.keys()
    assert any(c.startswith("no ip route") for c in writes_by_node["PDL9103DCS01"])
    assert any("ip route 10.136.0.0/16 Vlan900" in c for c in writes_by_node["PDL9103DCS01"])
    assert not [s for s in execute if s["phase"] == "after" and s["command"].startswith(("ip route", "no ip route", "configure terminal"))]
