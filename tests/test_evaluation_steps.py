"""Five-step evaluation: findings merged by cause, the suggested conclusion, the CAB chair level, and the job stages
that feed it (package checks, per-task AI review)."""
import shutil
from pathlib import Path

import pytest

from app.advisor import evaluation, shadow
from app.advisor.models import AdvisoryCreateRequest, BOSnapshot
from app.advisor.service import AdvisorService
from app.capabilities import scenario_review
from app.connectors.dcim import Inventory
from app.context import cr_context
from app.cr import detail as cr_detail
from app.cr.repository import CRRepository
from app.cr.sources import upsert_folder_cr
from app.storage.artifact_store import ArtifactStore
from tests.test_advisor_api import snapshot

CASES = Path(__file__).resolve().parents[1] / "data" / "benchmarks" / "cases"
SCRIPTS = [{"steps": [{"uid": "s1", "node": "HLC9106SVI04"}, {"uid": "s2", "node": "HLC9106SVI04"}, {"uid": "s3", "node": "HLC9106SVI03"}]}]
STAGES = [{"stage": name, "status": "COMPLETE", "reasons": []} for name in ("DOCS", "LINT", "IMPACT", "COORDINATION", "CAB_RULES", "AI_REVIEW")]
DEMO_BLAST = {"source": "DCIM/NIMS (dữ liệu demo)", "nodes": []}


def f(code, severity, origin="AUTOCAB_LINT", step_uid=None, refs=(), title="t", fid=None):
    return {"id": fid or f"{code}:{step_uid}:{title}", "origin": origin, "code": code, "severity": severity, "title": title,
            "detail": "d", "step_uid": step_uid, "evidence_refs": list(refs)}


def build(findings, stages=STAGES, blast=DEMO_BLAST, cab=None, inventory=None):
    return evaluation.build(findings, stages, cab or {}, blast, {}, SCRIPTS, inventory)


def test_one_ha_pair_seen_by_the_rule_and_by_impact_is_one_problem_and_needs_confirmation_on_demo_data():
    result = build([
        f("RULE-GEN-01-PAIR", "BLOCKING", "AUTOCAB_CAB", refs=["DCIM:ha:ha_hlc_svi"]),
        f("IMPACT_HA_BOTH_DISRUPTED", "WARNING", "AUTOCAB_CAB", refs=["DCIM:HLC9106SVI03"]),
    ])
    (problem,) = result["problems"]
    assert problem["key"] == "HA_PAIR" and problem["count"] == 2
    assert problem["steps"] == ["IMPACT", "RULES"] and problem["demo_data"]
    assert result["conclusion"]["hint"] == "CONFIRM"


def test_same_check_on_the_same_node_is_one_problem_and_code_on_real_data_suggests_return():
    rollbacks = [f("XCHK-ROLLBACK-REPEATS-CHANGE", "ERROR", step_uid="s1", title=str(i)) for i in range(4)]
    result = build(rollbacks + [f("XCHK-AFTER-VRF", "ERROR", step_uid="s2")])
    keys = {p["key"]: p for p in result["problems"]}
    assert keys["XCHK-ROLLBACK-REPEATS-CHANGE"]["count"] == 4 and keys["XCHK-ROLLBACK-REPEATS-CHANGE"]["nodes"] == ["HLC9106SVI04"]
    assert keys["XCHK-AFTER-VRF"]["level"] == "BLOCK"
    assert result["conclusion"]["hint"] == "RETURN"
    mop = next(s for s in result["steps"] if s["id"] == "MOP")
    assert mop["counts"]["block"] == 5 and len(mop["problems"]) == 2


def test_llm_findings_never_block_even_when_rated_high():
    result = build([f("UNIT-SYNTAX", "HIGH", "AUTOCAB_AI", title="HLC9106SVI04: cú pháp")])
    (problem,) = result["problems"]
    assert problem["level"] == "WARN" and problem["sources"] == ["AI"]
    assert result["conclusion"]["hint"] == "APPROVE"


def test_notes_and_information_are_not_problems():
    result = build([f("ACTION_RULE_INFERRED", "WARNING"), f("RISK-UNCLASSIFIED", "INFO")])
    assert result["problems"] == [] and result["conclusion"]["hint"] == "APPROVE"
    assert next(s for s in result["steps"] if s["id"] == "MOP")["counts"]["info"] == 1


def test_a_code_step_that_could_not_run_and_open_rule_questions_need_the_bo():
    stages = [*STAGES[:2], {"stage": "IMPACT", "status": "NOT_EVALUABLE", "reasons": ["Chưa nhập inventory offline có nguồn."]}, *STAGES[3:]]
    cab = {"groups": [{"group": "PILOT", "questions": ["Đã thử nghiệm trên LAB chưa?"]}]}
    result = build([], stages=stages, cab=cab)
    texts = [q["text"] for q in result["conclusion"]["questions"]]
    assert any("PILOT" in t for t in texts) and any("Ảnh hưởng & lịch" in t for t in texts)
    assert result["conclusion"]["hint"] == "CONFIRM"
    # the schedule check of the same step ran, the impact analysis did not
    assert next(s for s in result["steps"] if s["id"] == "IMPACT")["coverage"]["status"] == "PARTIAL"


@pytest.mark.parametrize("roles,level", [
    ({"N1": "POP_ROUTER", "N2": "LEAF"}, "BAN_TGD"),
    ({"N1": "PE", "N2": "LEAF"}, "BAN_GD_TT"),
    ({"N1": "LEAF"}, "LANH_DAO_PHONG"),
])
def test_cab_chair_follows_the_dcim_role_of_changed_nodes(roles, level):
    inventory = Inventory({"source": "test", "version": "1", "scope": "test", "coverage_complete": True,
                           "devices": [{"id": n, "name": n, "role": r, "confirmed": True} for n, r in roles.items()],
                           "services": [], "links": [], "ha_groups": [], "region_counts": {}})
    blast = {"source": "test", "nodes": [{"node": n, "asset_id": n, "change_steps": 3} for n in roles]
             + [{"node": "UNKNOWN01", "asset_id": None, "change_steps": 1}, {"node": "READONLY", "asset_id": "N1", "change_steps": 0}]}
    chair = build([], blast=blast, inventory=inventory)["conclusion"]["chair"]
    assert chair["level"] == level and chair["ref"] == evaluation.CHAIR_REF
    assert chair["unresolved_nodes"] == ["UNKNOWN01"]


def test_shadow_uses_the_conclusion_when_present():
    assert shadow.machine_recommendation({"evaluation": {"conclusion": {"hint": "RETURN"}}}) == "REJECT"
    # a blocking finding on demo data asks the BO to confirm; it is not a machine rejection
    assert shadow.machine_recommendation({"evaluation": {"conclusion": {"hint": "CONFIRM"}},
                                          "findings": [{"severity": "BLOCKING", "origin": "AUTOCAB_CAB"}]}) == "NO_BLOCKER"
    assert shadow.machine_at_decision({"evaluation": {"conclusion": {"hint": "CONFIRM"}}})["conclusion"] == "CONFIRM"


def test_job_reads_package_checks_and_builds_the_evaluation(monkeypatch):
    monkeypatch.setenv("LLM_API_KEY", "")
    source = snapshot()
    source["parsed"]["package_findings"] = [{"id": "x", "code": "MOP_NODE_SCOPE_REVIEW", "severity": "MEDIUM", "title": "Đối soát hồ sơ cần xác minh",
                                             "detail": "PE-02: node có 3 bước lệnh nhưng không có trong danh sách node khai báo (Affected Nodes).",
                                             "source": "mop.xlsx::Execute!E9", "node": "Toàn hồ sơ", "origin": "FILE"}]
    request = AdvisoryCreateRequest(snapshot_id=source["snapshot_id"], expected_source_revision="revision-1", stages=["DOCS", "LINT", "UNIT_REVIEW"])
    result = AdvisorService().evaluate(BOSnapshot.model_validate(source), request, "request-hash")
    docs = [x for x in result.findings if x.origin == "AUTOCAB_DOCS"]
    assert docs and docs[0].code == "MOP_NODE_SCOPE_REVIEW" and docs[0].evidence_refs == ["mop.xlsx::Execute!E9"]
    stages = {s.stage: s for s in result.stages}
    assert stages["DOCS"].status == "PARTIAL"            # no Check Before log comparison for this revision
    assert stages["UNIT_REVIEW"].status == "NOT_EVALUABLE"  # no LLM configured: skipped, not failed
    ev = result.evaluation
    assert [s["id"] for s in ev["steps"]] == ["DOCS", "MOP", "IMPACT", "RULES", "AI"]
    assert any(p["key"] == "MOP_NODE_SCOPE_REVIEW" for p in ev["problems"])
    assert ev["conclusion"]["hint"] in evaluation.HINTS


def test_per_task_ai_issues_become_non_blocking_findings(monkeypatch):
    monkeypatch.setattr("app.advisor.service.gateway.settings", lambda: type("S", (), {"configured": True, "model": "m"})())
    units = [{"id": "1:task", "name": "Change", "kind": "TASK", "llm": {"status": "COMPLETE", "issues": [
        {"type": "SYNTAX", "severity": "HIGH", "ref": "S2", "source": "Execute!E5", "node": "PE-01", "problem": "Sai cú pháp", "suggestion": "Sửa"}]}},
             {"id": "1:pre", "name": "Kiểm tra trước", "kind": "PRECHECK", "llm": {}}]
    monkeypatch.setattr(scenario_review, "review_now", lambda ctx, inv, cache, log=None: units)
    source = snapshot()
    request = AdvisoryCreateRequest(snapshot_id=source["snapshot_id"], expected_source_revision="revision-1", stages=["UNIT_REVIEW"])
    result = AdvisorService(review_db=Path("/tmp/unused.db")).evaluate(BOSnapshot.model_validate(source), request, "h")
    (finding,) = [x for x in result.findings if x.code == "UNIT-SYNTAX"]
    assert finding.origin == "AUTOCAB_AI" and finding.severity == "WARNING" and finding.evidence_refs == ["Execute!E5"]
    stage = next(s for s in result.stages if s.stage == "UNIT_REVIEW")
    assert (stage.status, stage.evaluated_units, stage.eligible_units) == ("COMPLETE", 1, 1)
    assert result.evaluation["conclusion"]["hint"] != "RETURN" or any(p["level"] == "BLOCK" and p["sources"] != ["AI"] for p in result.evaluation["problems"])


@pytest.fixture
def folder_cr(tmp_path):
    def load(case):
        if not (CASES / case).is_dir():
            pytest.skip("benchmark CR folder missing")
        cr_detail.SOURCES.clear()
        folder = tmp_path / case
        shutil.copytree(CASES / case, folder)
        repo = CRRepository(tmp_path / f"{case}.db")
        upsert_folder_cr(case, folder, repo, ArtifactStore(tmp_path / f"{case}-artifacts"))
        cr = repo.get_studio_cr(case)
        return cr, cr_detail.Locator(lambda _id: folder, lambda: [], lambda: tmp_path)
    yield load
    cr_detail.SOURCES.clear()


def test_undeclared_node_is_named_once(folder_cr):
    cr, locator = folder_cr("CR_BM_M16")
    source = cr_detail.parsed_source(cr, locator)
    scope = [x for x in source["snapshot"]["parsed"]["package_findings"] if x["code"] == "MOP_NODE_SCOPE_REVIEW"]
    assert len(scope) == 1 and scope[0]["detail"].startswith("BM-PE02:")
    rollback = [x for x in source["snapshot"]["parsed"]["package_findings"] if x["code"] == "ROLLBACK_REVIEW"]
    assert len(rollback) <= 1


def test_job_context_gives_the_tab_the_same_llm_inputs(folder_cr):
    """The job reviews from the snapshot and the tab from the files: same input hash, so they share cached results."""
    cr, locator = folder_cr("CR_BM_BASE")
    from_files = cr_context.build(cr, locator)
    from_snapshot = cr_context.from_snapshot(cr_detail.parsed_source(cr, locator)["snapshot"])
    tasks = [u for u in from_files["units"] if u["kind"] in ("TASK", "NODE_GROUP")]
    assert tasks
    for a, b in zip(tasks, [u for u in from_snapshot["units"] if u["kind"] in ("TASK", "NODE_GROUP")]):
        ra = scenario_review.llm_request(from_files, a, None, scenario_review.code_findings(a, from_files["units"], None, from_files["mop_findings"]))
        rb = scenario_review.llm_request(from_snapshot, b, None, scenario_review.code_findings(b, from_snapshot["units"], None, from_snapshot["mop_findings"]))
        assert scenario_review.input_hash(ra) == scenario_review.input_hash(rb)
        assert ra["DECLARED_NODES"]


def test_the_same_check_on_several_nodes_is_one_problem_listing_the_nodes():
    result = build([f("AMBIGUOUS_EXPECTED", "WARNING", step_uid="s1"), f("AMBIGUOUS_EXPECTED", "WARNING", step_uid="s3"),
                    f("XCHK-AFTER-VRF", "ERROR", step_uid="s1"), f("XCHK-AFTER-VRF", "ERROR", step_uid="s3")])
    keys = {p["key"]: p for p in result["problems"]}
    assert keys["AMBIGUOUS_EXPECTED"]["nodes"] == ["HLC9106SVI03", "HLC9106SVI04"] and keys["AMBIGUOUS_EXPECTED"]["count"] == 2
    assert keys["XCHK-AFTER-VRF"]["nodes"] == ["HLC9106SVI03", "HLC9106SVI04"] and keys["XCHK-AFTER-VRF"]["level"] == "BLOCK"


def test_ai_step_that_did_not_run_is_noted_but_does_not_change_the_suggestion():
    stages = [*STAGES[:-1], {"stage": "UNIT_REVIEW", "status": "FAILED", "reasons": ["Change: Không gọi được LLM (HTTPStatusError)."]},
              {"stage": "AI_REVIEW", "status": "FAILED", "reasons": ["4/4 lời gọi LLM lỗi; nhận định AI có thể thiếu."]}]
    result = build([], stages=stages)
    assert next(s for s in result["steps"] if s["id"] == "AI")["coverage"]["status"] == "NONE"
    assert result["conclusion"]["hint"] == "APPROVE" and "không chạy được" in result["conclusion"]["notes"][0]


def test_chair_is_unknown_when_no_node_is_on_dcim():
    blast = {"source": "test", "nodes": [{"node": "X1", "asset_id": None, "change_steps": 2}]}
    chair = build([], blast=blast, inventory=None)["conclusion"]["chair"]
    assert chair["level"] == "UNKNOWN" and chair["unresolved_nodes"] == ["X1"]


def test_unit_review_reply_wrapped_in_text_is_still_read():
    assert scenario_review.parse_json('Kết quả:\n```json\n{"verdict": "OK", "issues": []}\n```') == {"verdict": "OK", "issues": []}
    with pytest.raises(ValueError):
        scenario_review.parse_json("không có JSON")
