import pytest
"""AI review as a pipeline stage: run-log events with structured data, LLM findings that cannot block, graceful degradation."""
from pathlib import Path

from app.advisor import decision_opinion
from app.advisor.models import AdvisoryCreateRequest, BOSnapshot
from app.advisor.progress import _safe_data
from app.advisor.service import AdvisorService
from app.advisor.store import AdvisorStore

from tests.test_advisor_api import snapshot


class FakeProgress:
    def __init__(self):
        self.events = []

    def start(self, step, message):
        self.events.append((step, "INFO", "STEP_STARTED", message, None))

    def finish(self, step, message, outcome="COMPLETE"):
        self.events.append((step, "INFO", "STEP_FINISHED", message, outcome))

    def emit(self, step, message, *, level="INFO", code="PROGRESS", data=None, **kw):
        self.events.append((step, level, code, message, data))

    def cached(self, step, key, producer):
        return producer()

    job_id = "job-test"


def canned(**over):
    result = {"status": "COMPLETE", "preset": "structured", "model": "m", "calls": 24, "tokens": 1234, "rule_issues": 2,
              "dropped_contradicted": 1, "dropped_unconfirmed": 1, "dropped_refuted": 0, "candidates": [],
              "opinion": {"decision": "REJECT", "confidence": None, "summary": "CR làm gì đó.", "reason_codes": ["INCOMPLETE_DOCS"], "uncertainties": ["cần LLD"],
                          "dropped_unverified_issues": 2, "issues": [
                              {"title": "Lỗi từ code", "severity": "BLOCKING", "category": "INCOMPLETE_DOCS", "detail": "d", "evidence": "E1", "source": "rule:XCHK-AFTER-VRF"},
                              {"title": "LLM xác nhận", "severity": "MAJOR", "category": "UNCLEAR_IMPACT", "detail": "vì sao", "evidence": "show ip route", "source": "llm:safety",
                               "confirmed": True, "votes": "3/3", "trail": ["Nêu bởi: safety (3/3 lượt)", "Kiểm chứng đối kháng: TRUE, TRUE"]},
                              {"title": "LLM gợi ý", "severity": "MINOR", "category": "OTHER", "detail": "ít lượt", "evidence": "show logging", "source": "llm:tests",
                               "confirmed": False, "votes": "1/3", "trail": ["Phiếu: 1/3 lượt"]}]}}
    result.update(over)
    return result


def run(monkeypatch, resolver, ask):
    monkeypatch.setattr(decision_opinion, "ask_preset", ask)
    request = AdvisoryCreateRequest(snapshot_id=snapshot()["snapshot_id"], expected_source_revision="revision-1", stages=["AI_REVIEW"])
    progress = FakeProgress()
    result = AdvisorService(folder_resolver=resolver).evaluate(BOSnapshot.model_validate(snapshot()), request, "request-hash", progress=progress)
    return result, progress


def test_ai_review_stage_logs_every_step_and_llm_findings_cannot_block(monkeypatch):
    def ask(folder, preset, log=None, perspectives=None):
        # the job asks only the CR-wide questions no other step covers (benchmark_layers.py)
        assert perspectives == ["intent", "tests"]
        log("INFO", "AI_FACTS", "Đã dựng bảng chuẩn", {"findings": {"XCHK-AFTER-VRF": 2}})
        log("INFO", "AI_CALL", 'Câu hỏi "safety" lượt 1/3: 3,1 giây', {"perspective": "safety", "tokens": 7000})
        return canned()
    result, progress = run(monkeypatch, lambda cr_id: Path("."), ask)
    stage = next(s for s in result.stages if s.stage == "AI_REVIEW")
    assert stage.status == "COMPLETE"
    codes = [e[2] for e in progress.events if e[0] == "AI_REVIEW"]
    assert codes[0] == "STEP_STARTED" and "AI_FACTS" in codes and "AI_CALL" in codes and codes[-1] == "STEP_FINISHED"
    assert next(e for e in progress.events if e[2] == "AI_CALL")[4]["tokens"] == 7000          # structured data reaches the log
    ai = [f for f in result.findings if f.origin == "AUTOCAB_AI"]
    assert {f.title: f.severity for f in ai} == {"LLM xác nhận": "WARNING", "LLM gợi ý": "INFO"}   # code findings are not duplicated, nothing blocks
    assert "Kiểm chứng đối kháng: TRUE, TRUE" in next(f for f in ai if f.title == "LLM xác nhận").detail
    assert result.ai_review["counts"] == {"rule": 2, "llm_confirmed": 1, "hints": 1, "dropped_contradicted": 1, "dropped_unconfirmed": 1, "dropped_refuted": 0, "dropped_unverified": 2}
    assert result.ai_review["decision_hint"] == "REJECT" and result.ai_review["tokens"] == 1234


def test_ai_review_without_source_files_is_not_evaluable_not_an_error(monkeypatch):
    result, progress = run(monkeypatch, lambda cr_id: None, lambda *a, **k: (_ for _ in ()).throw(AssertionError("must not call the LLM")))
    stage = next(s for s in result.stages if s.stage == "AI_REVIEW")
    assert stage.status == "NOT_EVALUABLE" and "file nguồn" in stage.reasons[0]
    assert result.ai_review["status"] == "NOT_EVALUABLE" and not [f for f in result.findings if f.origin == "AUTOCAB_AI"]


def test_ai_review_failure_does_not_fail_the_advisory(monkeypatch):
    result, _ = run(monkeypatch, lambda cr_id: Path("."), lambda *a, **k: {"status": "FAILED", "reasons": ["HTTPStatusError"], "opinion": None})
    assert next(s for s in result.stages if s.stage == "AI_REVIEW").status == "FAILED"
    assert result.status == "PARTIAL" and result.ai_review["status"] == "FAILED"


def test_event_data_round_trips_and_is_redacted(tmp_path):
    assert _safe_data({"authorization": "Bearer abc123", "n": 3, "nested": {"api_key": "api_key=sk-zzz"}})["authorization"] == "Bearer [REDACTED]"
    assert _safe_data({"nested": {"k": "api_key=sk-zzz"}})["nested"]["k"] == "api_key=[REDACTED]"
    assert len(_safe_data(list(range(500)))) == 40
    store = AdvisorStore(tmp_path / "a.db")
    snap = BOSnapshot.model_validate(snapshot())
    from app.advisor.service import canonical_hash
    store.put_snapshot(snap, canonical_hash(snap.model_dump(mode="json")))
    request = AdvisoryCreateRequest(snapshot_id=snap.snapshot_id, expected_source_revision="revision-1")
    job, _ = store.enqueue_job(request, "key", canonical_hash(request.model_dump(mode="json")))
    row = store.claim_job("owner")
    store.append_event(job.job_id, "owner", row["attempts"], "AI_REVIEW", "msg", code="AI_CALL", data={"tokens": 5})
    store.append_event(job.job_id, "owner", row["attempts"], "AI_REVIEW", "plain", code="PROGRESS")
    events = [e for e in store.events(job.job_id) if e["step"] == "AI_REVIEW"]
    assert events[0]["data"] == {"tokens": 5} and events[1]["data"] is None


def test_ai_feedback_endpoint_stores_labels_and_detail_returns_them(tmp_path, monkeypatch):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient

    from app.api import cab_common, cab_compat
    from app.cr.repository import CRRepository
    from app.samples.cab_cases import seed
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
    post = {"Origin": "http://127.0.0.1:8000", "X-CAB-Demo": "1"}
    body = {"advisory_id": "adv-1", "finding_id": "ai:abc", "verdict": "TRUE"}
    assert client.post("/api/crs/CR_CASE_05_HA_BOTH/ai-feedback", json=body).status_code == 403
    assert client.post("/api/crs/CR_CASE_05_HA_BOTH/ai-feedback", json={**body, "verdict": "MAYBE"}, headers=post).status_code == 400
    assert client.post("/api/crs/CR_CASE_05_HA_BOTH/ai-feedback", json={**body, "finding_id": "xchk:1"}, headers=post).status_code == 400
    assert client.post("/api/crs/CR_CASE_05_HA_BOTH/ai-feedback", json=body, headers=post).json() == {"saved": True}
    assert client.post("/api/crs/CR_CASE_05_HA_BOTH/ai-feedback", json={**body, "verdict": "FALSE"}, headers=post).status_code == 200
    from app.advisor.decision_opinion import FeedbackStore
    assert FeedbackStore(tmp_path / "a.db").latest("CR_CASE_05_HA_BOTH", "adv-1") == {"ai:abc": "FALSE"}   # the later click wins
    detail = client.get("/api/crs/CR_CASE_05_HA_BOTH").json()
    assert detail["autocab"]["ai_feedback"] == {}   # no advisory yet, so nothing to attach


@pytest.mark.parametrize("failed,status", [(4, "FAILED"), (1, "PARTIAL"), (0, "COMPLETE")])
def test_failed_llm_calls_are_reported_not_hidden(monkeypatch, failed, status):
    """Gateway down: every question failing is a review that did not run, not one that found nothing."""
    result, _ = run(monkeypatch, lambda cr_id: Path("."), lambda folder, preset, log=None, perspectives=None:
                    canned(question_calls=4, failed_calls=failed, opinion={**canned()["opinion"], "issues": []}))
    stage = next(s for s in result.stages if s.stage == "AI_REVIEW")
    assert (stage.status, stage.evaluated_units, stage.eligible_units) == (status, 4 - failed, 4)
    notes = result.evaluation["conclusion"]["notes"]
    assert bool(notes) == (failed > 0)
