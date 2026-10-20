"""Canonical criteria: scoring, settling, mapping many wordings to one criterion, effects on the review and the BO vote API."""
import json
from pathlib import Path

import pytest

from app.advisor import criteria as C
from app.advisor import decision_opinion
from app.advisor.models import AdvisoryCreateRequest, BOSnapshot
from app.advisor.service import AdvisorService
from tests.test_ai_review_stage import FakeProgress, canned
from tests.test_advisor_api import snapshot


def store(tmp_path):
    return C.CriteriaStore(tmp_path / "c.db")


def test_confidence_needs_enough_agreeing_crs():
    assert C.wilson_lower(5, 5) >= C.MIN_CONFIDENCE and C.wilson_lower(4, 5) < C.MIN_CONFIDENCE
    assert not C.assess({"REQUIRED": 3, "NOT_APPLICABLE": 0, "CONTEXTUAL": 0})["settled"]     # too few CRs to settle, however unanimous
    assert C.wilson_lower(8, 9) >= C.MIN_CONFIDENCE and C.wilson_lower(5, 9) < C.MIN_CONFIDENCE
    assert C.assess({"REQUIRED": 5, "NOT_APPLICABLE": 0, "CONTEXTUAL": 0})["state"] == "REQUIRED"
    contested = C.assess({"REQUIRED": 5, "NOT_APPLICABLE": 4, "CONTEXTUAL": 0})
    assert not contested["settled"] and contested["leader"] == "REQUIRED"   # a split BO does not settle anything


def test_one_vote_per_cr_latest_wins_and_settling(tmp_path):
    s = store(tmp_path)
    cid = "crit-blast-radius"
    for n in range(5):
        s.vote(cid, f"CR{n}", "REQUIRED")
    assert s.status(cid)["state"] == "REQUIRED"
    s.vote(cid, "CR0", "NOT_APPLICABLE")                                # BO changes their mind on CR0
    assert s.counts(cid) == {"REQUIRED": 4, "NOT_APPLICABLE": 1, "CONTEXTUAL": 0}
    assert not s.status(cid)["settled"]
    s.vote(cid, "CR0", "NOT_APPLICABLE"); s.vote(cid, "CR0", "NOT_APPLICABLE")   # repeating on the same CR never adds weight
    assert sum(s.counts(cid).values()) == 5
    with pytest.raises(ValueError):
        s.vote(cid, "CR9", "MAYBE")
    with pytest.raises(KeyError):
        s.vote("crit-missing", "CR9", "REQUIRED")


def test_propose_merges_near_duplicates_and_seed_is_present(tmp_path):
    s = store(tmp_path)
    assert len(s.list()) == len(C.SEED)
    existing = next(c for c in s.list() if c["id"] == "crit-blast-radius")
    assert s.propose(existing["statement"] + " Cần nêu rõ.") == "crit-blast-radius"
    new = s.propose("Cấu hình route-policy phải được xác nhận hoạt động sau thay đổi.", "INCOMPLETE_DOCS")
    assert new.startswith("crit-p-") and s.propose("Cấu hình route-policy phải được xác nhận hoạt động sau thay đổi.") == new


def test_different_wordings_map_to_one_criterion_and_loose_fits_become_new(tmp_path):
    s = store(tmp_path)
    issues = [{"title": "Blast radius không được mô tả", "detail": ""}, {"title": "Phạm vi ảnh hưởng của PDL9103DCS01 chưa nêu", "detail": ""},
              {"title": "Lệnh vrf member lặp lại không cần thiết", "detail": ""}]

    def chat(system, user):
        return json.dumps({"mapping": [
            {"i": 0, "fit": 5, "criterion_id": "crit-blast-radius"}, {"i": 1, "fit": 4, "criterion_id": "crit-blast-radius"},
            {"i": 2, "fit": 2, "criterion_id": "crit-no-manual-in-config", "new_statement": "Không để lệnh cấu hình thừa hoặc lặp lại trong MOP.", "category": "INCOMPLETE_DOCS"}]})
    ids = C.canonicalize(issues, s, chat=chat)
    assert ids[0] == ids[1] == "crit-blast-radius"
    assert ids[2].startswith("crit-p-") and s.get(ids[2])["statement"].startswith("Không để lệnh")   # weak fit -> new criterion, not a forced grouping


def test_canonicalize_falls_back_to_keywords_when_the_llm_fails(tmp_path):
    s = store(tmp_path)
    ids = C.canonicalize([{"title": "Thiếu mô tả bán kính ảnh hưởng và luồng lưu lượng", "detail": ""}], s, chat=lambda a, b: (_ for _ in ()).throw(ValueError("bad")))
    assert ids == ["crit-blast-radius"]


def run_stage(monkeypatch, tmp_path, votes):
    s = store(tmp_path)
    for cid, choice, n in votes:
        for k in range(n):
            s.vote(cid, f"OTHER{k}", choice)
    from app.advisor import criteria_eval
    monkeypatch.setattr(criteria_eval, "evaluate", lambda folder, catalog, log=None, **kw: [
        {"criterion_id": "crit-blast-radius", "verdict": "FAIL", "reason": "r", "evidence": "e", "method": "llm", "agreement": "2/2", "statement": "s", "category": "UNCLEAR_IMPACT"}])
    monkeypatch.setattr(decision_opinion, "ask_preset", lambda folder, preset, log=None, **kw: canned())
    monkeypatch.setattr(C, "canonicalize", lambda issues, store, chat=None, log=None: ["crit-blast-radius" if "xác nhận" in i["title"] else "crit-check-measurable" for i in issues])
    request = AdvisoryCreateRequest(snapshot_id=snapshot()["snapshot_id"], expected_source_revision="revision-1", stages=["AI_REVIEW"])
    progress = FakeProgress()
    result = AdvisorService(folder_resolver=lambda cr: Path("."), criteria_store=s).evaluate(BOSnapshot.model_validate(snapshot()), request, "h", progress=progress)
    return result, progress


def test_review_maps_findings_to_criteria_and_settled_not_applicable_is_suppressed(monkeypatch, tmp_path):
    result, _ = run_stage(monkeypatch, tmp_path, [])
    ai = [f for f in result.findings if f.origin == "AUTOCAB_AI"]
    assert {f.criterion_id for f in ai} == {"crit-blast-radius", "crit-check-measurable"}
    assert {c["criterion_id"] for c in result.ai_review["criteria"]} == {"crit-blast-radius", "crit-check-measurable"}
    (tmp_path / "x").mkdir()
    result, progress = run_stage(monkeypatch, tmp_path / "x", [("crit-blast-radius", "NOT_APPLICABLE", 5)])
    assert "crit-blast-radius" not in {f.criterion_id for f in result.findings}
    assert result.ai_review["suppressed_by_criteria"] == 1
    assert any(e[2] == "AI_SUPPRESSED" for e in progress.events)


def test_settled_required_is_labelled_and_contextual_is_informational(monkeypatch, tmp_path):
    result, _ = run_stage(monkeypatch, tmp_path, [("crit-blast-radius", "REQUIRED", 5), ("crit-check-measurable", "CONTEXTUAL", 5)])
    by = {f.criterion_id: f for f in result.findings if f.origin == "AUTOCAB_AI"}
    assert by["crit-blast-radius"].severity == "WARNING" and "đã chốt Bắt buộc" in by["crit-blast-radius"].detail
    assert by["crit-check-measurable"].severity == "INFO" and "Tùy" in by["crit-check-measurable"].detail


def test_settled_not_applicable_resurfaces_for_a_deterministic_audit_sample(tmp_path):
    hits = [C.audit_surfaces("crit-blast-radius", f"CR{n}") for n in range(400)]
    assert 0.05 < sum(hits) / 400 < 0.16                                  # roughly one CR in ten is shown anyway as a drift check
    assert C.audit_surfaces("crit-blast-radius", "CR7") == C.audit_surfaces("crit-blast-radius", "CR7")


def test_criteria_vote_api_updates_the_queue(tmp_path, monkeypatch):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient

    from app.advisor.store import AdvisorStore
    from app.api import cab_common, cab_compat
    from app.cr.repository import CRRepository
    from app.samples.cab_cases import seed
    from app.storage.artifact_store import ArtifactStore

    monkeypatch.setattr(cab_common, "_DATA_DIR", tmp_path / "cab")
    (tmp_path / "cab" / "uploads").mkdir(parents=True)
    app = FastAPI(); app.include_router(cab_compat.router)
    app.state.cr_repository = CRRepository(tmp_path / "a.db"); app.state.advisor_store = AdvisorStore(tmp_path / "adv.db")
    app.state.artifact_store = ArtifactStore(tmp_path / "art"); app.state.criteria_store = C.CriteriaStore(tmp_path / "a.db"); seed(app.state.cr_repository)
    client = TestClient(app, headers={"Host": "127.0.0.1:8000"})
    post = {"Origin": "http://127.0.0.1:8000", "X-CAB-Demo": "1"}
    body = {"criterion_id": "crit-blast-radius", "choice": "REQUIRED"}
    assert client.post("/api/crs/CR_CASE_05_HA_BOTH/criteria-vote", json=body).status_code == 403
    assert client.post("/api/crs/CR_CASE_05_HA_BOTH/criteria-vote", json={**body, "choice": "MAYBE"}, headers=post).status_code == 400
    assert client.post("/api/crs/CR_CASE_05_HA_BOTH/criteria-vote", json={**body, "criterion_id": "nope"}, headers=post).status_code == 404
    queue = client.post("/api/crs/CR_CASE_05_HA_BOTH/criteria-vote", json=body, headers=post).json()
    assert queue["pending"] == [] and queue["thresholds"] == {}                  # no advisory yet, so nothing is queued
    assert app.state.criteria_store.counts("crit-blast-radius")["REQUIRED"] == 1
    catalog = client.get("/api/criteria").json()
    assert any(c["id"] == "crit-blast-radius" and c["status"]["votes"] == 1 for c in catalog)



# ---- automatic grading of every criterion ------------------------------------

REAL = Path(__file__).resolve().parents[2] / "cab-assistant" / "CR_NORMAL_IP_20025594869"


def verdicts(rows):
    return {r["criterion_id"].replace("crit-", ""): r["verdict"] for r in rows}


@pytest.mark.skipif(not REAL.is_dir(), reason="sample CR folder missing")
def test_every_criterion_is_graded_code_first_and_llm_only_decides_the_rest(tmp_path):
    import httpx
    from app.advisor import criteria_eval
    s = store(tmp_path)
    asked = []

    def handler(request):
        body = json.loads(request.content)
        asked.append(body["messages"][1]["content"])
        ids = [line[2:].split(":")[0] for line in body["messages"][1]["content"].split("##### TABLE")[0].splitlines() if line.startswith("- crit-")]
        grades = [{"criterion_id": c, "verdict": "FAIL", "reason": "thiếu", "evidence": "terminal length 0"} if c == "crit-blast-radius"
                  else {"criterion_id": c, "verdict": "PASS", "reason": "ok", "evidence": ""} for c in ids]     # PASS without evidence must not count
        return httpx.Response(200, json={"choices": [{"message": {"content": json.dumps({"grades": grades})}}], "usage": {"total_tokens": 9}})
    import os
    os.environ.setdefault("LLM_MODEL_NAME", "m"); os.environ.setdefault("LLM_API_KEY", "k")
    logs = []
    rows = criteria_eval.evaluate(REAL, s.list(), client=httpx.Client(transport=httpx.MockTransport(handler)), log=lambda l, c, m, d=None: logs.append(c))
    v = verdicts(rows)
    assert len(rows) == len(s.list())                                        # every criterion gets a grade
    assert v["health-check-all-nodes"] == "FAIL" and v["make-before-break"] == "FAIL" and v["post-check-targeted"] == "FAIL"   # code
    assert v["rollback-symmetric"] == "PASS" and v["pre-check-baseline"] == "PASS" and v["personnel-filled"] == "FAIL"
    assert next(r for r in rows if r["criterion_id"] == "crit-make-before-break")["method"] == "rule"
    assert v["blast-radius"] == "FAIL" and next(r for r in rows if r["criterion_id"] == "crit-blast-radius")["agreement"] == "2/2"
    assert v["rollback-order"] == "UNSURE"                                   # the LLM said PASS twice but quoted no evidence
    assert "crit-health-check-all-nodes" not in asked[0].split("##### TABLE")[0]   # code-graded criteria are not sent to the LLM
    assert {"AI_CRITERIA_RULES", "AI_CRITERIA_CALL", "AI_CRITERIA_EVAL"} <= set(logs)


@pytest.mark.skipif(not REAL.is_dir(), reason="sample CR folder missing")
def test_disagreeing_llm_passes_are_unsure(tmp_path):
    import httpx
    from app.advisor import criteria_eval
    s = store(tmp_path)
    calls = []

    def handler(request):
        calls.append(1)
        verdict = "FAIL" if len(calls) == 1 else "NOT_APPLICABLE"
        ids = [l[2:].split(":")[0] for l in json.loads(request.content)["messages"][1]["content"].split("##### TABLE")[0].splitlines() if l.startswith("- crit-")]
        return httpx.Response(200, json={"choices": [{"message": {"content": json.dumps({"grades": [{"criterion_id": c, "verdict": verdict, "reason": "x", "evidence": "terminal length 0"} for c in ids]})}}], "usage": {"total_tokens": 1}})
    import os
    os.environ.setdefault("LLM_MODEL_NAME", "m"); os.environ.setdefault("LLM_API_KEY", "k")
    rows = criteria_eval.evaluate(REAL, s.list(), client=httpx.Client(transport=httpx.MockTransport(handler)))
    row = next(r for r in rows if r["criterion_id"] == "crit-blast-radius")
    assert row["verdict"] == "UNSURE" and "không thống nhất" in row["reason"]


def test_queue_groups_by_what_the_bo_must_do(tmp_path):
    from app.api.cab_common import _criteria_queue
    s = store(tmp_path)
    for n in range(5):
        s.vote("crit-blast-radius", f"X{n}", "REQUIRED")            # settled Bắt buộc
        s.vote("crit-personnel-filled", f"X{n}", "NOT_APPLICABLE")  # settled Không áp dụng
    row = lambda cid, verdict: {"criterion_id": cid, "verdict": verdict, "reason": "", "evidence": "", "method": "rule", "agreement": None, "statement": cid, "category": "OTHER"}
    advisory = {"ai_review": {"scoreboard": [row("crit-blast-radius", "FAIL"), row("crit-personnel-filled", "FAIL"), row("crit-check-measurable", "FAIL"),
                                              row("crit-pair-sequence", "UNSURE"), row("crit-rollback-symmetric", "PASS"), row("crit-make-before-break", "NOT_APPLICABLE")]}}
    q = _criteria_queue(s, "CR_Z", advisory)
    ids = lambda key: sorted(i["criterion_id"].replace("crit-", "") for i in q[key])
    assert ids("violations") == ["blast-radius"]                       # settled required + failing: reported, not asked
    assert ids("pending") == ["check-measurable", "pair-sequence"]      # failing/unsure and not settled: the BO chooses (FAIL first)
    assert q["pending"][0]["verdict"] == "FAIL"
    assert ids("passed") == ["make-before-break", "rollback-symmetric"]
    settled_ids = ids("settled")
    assert settled_ids == ["personnel-filled"] or "personnel-filled" in ids("pending")   # hidden, except the periodic audit sample


@pytest.mark.skipif(not REAL.is_dir(), reason="sample CR folder missing")
def test_fail_because_something_is_missing_needs_no_quote_but_pass_always_does(tmp_path):
    import httpx
    from app.advisor import criteria_eval
    s = store(tmp_path)

    def handler(request):
        ids = [l[2:].split(":")[0] for l in json.loads(request.content)["messages"][1]["content"].split("##### TABLE")[0].splitlines() if l.startswith("- crit-")]
        grades = [{"criterion_id": c, "verdict": "FAIL", "reason": "Hồ sơ không mô tả.", "evidence": "", "absence": True} if c == "crit-blast-radius"
                  else {"criterion_id": c, "verdict": "FAIL", "reason": "sai", "evidence": "", "absence": False} if c == "crit-pair-sequence"
                  else {"criterion_id": c, "verdict": "PASS", "reason": "ok", "evidence": "", "absence": True} for c in ids]
        return httpx.Response(200, json={"choices": [{"message": {"content": json.dumps({"grades": grades})}}], "usage": {"total_tokens": 1}})
    import os
    os.environ.setdefault("LLM_MODEL_NAME", "m"); os.environ.setdefault("LLM_API_KEY", "k")
    rows = {r["criterion_id"]: r for r in criteria_eval.evaluate(REAL, s.list(), client=httpx.Client(transport=httpx.MockTransport(handler)))}
    assert rows["crit-blast-radius"]["verdict"] == "FAIL" and "thiếu sót" in rows["crit-blast-radius"]["reason"]     # absence, both passes agree
    assert rows["crit-pair-sequence"]["verdict"] == "UNSURE"                                                          # FAIL with neither evidence nor absence
    assert rows["crit-rollback-order"]["verdict"] == "UNSURE"                                                         # a PASS can never rest on "absence"
