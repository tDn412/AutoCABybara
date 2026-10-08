"""Contract and failure tests; these do not measure real-model judgment quality."""
import json
from datetime import datetime, timedelta, timezone

import httpx
import pytest
from pydantic import ValidationError

from app.advisor.test_evaluation import EvidenceCapture, EvaluationInput, evaluate_test, from_checklist_record
from app.advisor.test_evaluation_store import EvaluationStore
from app.advisor.test_evaluation_service import evaluate_checklist_record
from app.advisor.test_capture import from_ssh_result


def sample(*, complete=True, node="PE-01", command="show bgp summary"):
    return EvaluationInput(
        cr_id="CR-TEST", source_revision="rev-1", step_uid="step-1",
        expected_source="Sheet1!F5", action="Kiểm tra BGP sau tác động",
        command="show bgp summary", expected="Các BGP peer ở trạng thái Established",
        node="PE-01", phase="POST_CHECK",
        captures=[EvidenceCapture(
            capture_id="after", source_ref="capture:after", kind="SSH_OUTPUT",
            text="Peer 192.0.2.1 Established\nPeer 192.0.2.2 Idle", node=node,
            command=command, captured_at=datetime.now(timezone.utc), complete=complete,
            exit_code=0,
        )],
    )


def provider_response(payload):
    return httpx.Response(200, json={"choices": [{"message": {"content": json.dumps(payload)}}]})


def test_context_and_output_reach_model_and_grounded_fail_is_accepted(monkeypatch):
    monkeypatch.setenv("LLM_MODEL_NAME", "test-model")
    monkeypatch.setenv("LLM_API_KEY", "test-key")
    requests = []

    def handle(request):
        requests.append(json.loads(request.content))
        return provider_response({
            "verdict": "FAIL", "reason": "One peer is Idle.",
            "evidence": [{"capture_id": "after", "quote": "Peer 192.0.2.2 Idle"}],
            "missing_evidence": [],
        })

    with httpx.Client(transport=httpx.MockTransport(handle)) as client:
        result = evaluate_test(sample(), client=client)
    assert result.status == "COMPLETE"
    assert result.verdict == "FAIL"
    supplied = json.loads(requests[0]["messages"][1]["content"])
    assert supplied["action"] == "Kiểm tra BGP sau tác động"
    assert supplied["expected"] == "Các BGP peer ở trạng thái Established"
    assert supplied["captures"][0]["text"].endswith("Peer 192.0.2.2 Idle")


@pytest.mark.parametrize("payload", [
    {"verdict": "PASS", "reason": "looks good", "evidence": [], "missing_evidence": []},
    {"verdict": "PASS", "reason": "looks good", "evidence": [{"capture_id": "after", "quote": "Invented"}], "missing_evidence": []},
    {"verdict": "PASS", "reason": "looks good", "evidence": [{"capture_id": "other", "quote": "Idle"}], "missing_evidence": []},
    {"verdict": "PASS", "reason": "looks good", "evidence": [{"capture_id": "after", "quote": "Idle"}], "missing_evidence": ["before output"]},
    {"verdict": "APPROVED", "reason": "looks good", "evidence": [], "missing_evidence": []},
])
def test_invalid_or_unsupported_decisive_reply_is_inconclusive(monkeypatch, payload):
    monkeypatch.setenv("LLM_MODEL_NAME", "test-model")
    monkeypatch.setenv("LLM_API_KEY", "test-key")
    with httpx.Client(transport=httpx.MockTransport(lambda _: provider_response(payload))) as client:
        result = evaluate_test(sample(), client=client)
    assert result.status == "FAILED"
    assert result.verdict == "INCONCLUSIVE"


@pytest.mark.parametrize("source,reason", [
    (lambda: sample(complete=False), "incomplete"),
    (lambda: sample(node="PE-02"), "target"),
    (lambda: sample(command="show version"), "command"),
])
def test_mismatched_or_partial_evidence_never_calls_llm(source, reason):
    result = evaluate_test(source())
    assert result.status == "UNAVAILABLE"
    assert result.verdict == "INCONCLUSIVE"
    assert reason in result.reason


def test_missing_capture_and_naive_timestamp():
    case = sample().model_copy(update={"captures": []})
    result = evaluate_test(case)
    assert result.verdict == "INCONCLUSIVE"
    with pytest.raises(ValidationError):
        EvidenceCapture(capture_id="c", source_ref="c", kind="SSH_OUTPUT", text="ok",
                        node="PE-01", command="show version", captured_at="2026-10-07T10:00:00")


def test_ssh_transport_error_is_not_a_failed_expected_result():
    source = sample()
    bad_capture = source.captures[0].model_copy(update={
        "text": "Permission denied", "exit_code": 255, "collection_status": "TRANSPORT_ERROR",
    })
    result = evaluate_test(source.model_copy(update={"captures": [bad_capture]}))
    assert result.verdict == "INCONCLUSIVE"
    assert result.status == "UNAVAILABLE"


def test_nonzero_ssh_exit_can_be_evidence_of_failed_expectation(monkeypatch):
    monkeypatch.setenv("LLM_MODEL_NAME", "test-model")
    monkeypatch.setenv("LLM_API_KEY", "test-key")
    source = sample()
    capture = source.captures[0].model_copy(update={
        "text": "100% packet loss", "exit_code": 1,
    })
    source = source.model_copy(update={"captures": [capture], "command": "ping 192.0.2.1",
                                       "expected": "Ping thành công"})
    capture = capture.model_copy(update={"command": "ping 192.0.2.1"})
    source = source.model_copy(update={"captures": [capture]})
    payload = {"verdict": "FAIL", "reason": "All packets were lost.",
               "evidence": [{"capture_id": "after", "quote": "100% packet loss"}],
               "missing_evidence": []}
    with httpx.Client(transport=httpx.MockTransport(lambda _: provider_response(payload))) as client:
        result = evaluate_test(source, client=client)
    assert result.status == "COMPLETE"
    assert result.verdict == "FAIL"


def test_completed_ssh_capture_requires_exit_code():
    with pytest.raises(ValidationError, match="requires an exit code"):
        EvidenceCapture(capture_id="bad", source_ref="run", kind="SSH_OUTPUT",
                        text="output", node="PE-01", command="show version",
                        captured_at=datetime.now(timezone.utc))


def test_template_placeholder_stays_inconclusive():
    case = sample().model_copy(update={"expected": "Kết quả mong muốn"})
    result = evaluate_test(case)
    assert result.verdict == "INCONCLUSIVE"
    assert result.status == "UNAVAILABLE"


def test_baseline_only_cannot_support_pass(monkeypatch):
    monkeypatch.setenv("LLM_MODEL_NAME", "test-model")
    monkeypatch.setenv("LLM_API_KEY", "test-key")
    case = sample()
    baseline = case.captures[0].model_copy(update={"capture_id": "before", "kind": "BASELINE_OUTPUT"})
    case = case.model_copy(update={"captures": [baseline, case.captures[0]]})
    payload = {"verdict": "PASS", "reason": "Baseline was healthy.",
               "evidence": [{"capture_id": "before", "quote": "Established"}],
               "missing_evidence": []}
    with httpx.Client(transport=httpx.MockTransport(lambda _: provider_response(payload))) as client:
        result = evaluate_test(case, client=client)
    assert result.verdict == "INCONCLUSIVE"
    assert result.status == "FAILED"


def test_baseline_after_observation_is_inconclusive():
    source = sample()
    baseline = source.captures[0].model_copy(update={
        "capture_id": "before", "kind": "BASELINE_OUTPUT",
        "captured_at": source.captures[0].captured_at + timedelta(seconds=1),
    })
    result = evaluate_test(source.model_copy(update={"captures": [baseline, source.captures[0]]}))
    assert result.status == "UNAVAILABLE"
    assert result.verdict == "INCONCLUSIVE"


def test_timeout_is_evaluator_failure_not_a_test_failure(monkeypatch):
    monkeypatch.setenv("LLM_MODEL_NAME", "test-model")
    monkeypatch.setenv("LLM_API_KEY", "test-key")
    monkeypatch.setattr("app.advisor.llm.time.sleep", lambda _: None)

    def handle(request):
        raise httpx.ReadTimeout("timeout", request=request)

    with httpx.Client(transport=httpx.MockTransport(handle)) as client:
        result = evaluate_test(sample(), client=client)
    assert result.status == "FAILED"
    assert result.verdict == "INCONCLUSIVE"


def test_store_preserves_history_and_revision_without_raw_capture(tmp_path):
    store = EvaluationStore(tmp_path / "test_eval.db")
    source = sample()
    result = evaluate_test(source.model_copy(update={"captures": []}))
    first = store.save(source, result)
    second = store.save(source, result)
    assert first.evaluation_id != second.evaluation_id
    assert len(store.for_step("CR-TEST", "step-1", "rev-1")) == 2
    assert store.for_step("CR-TEST", "step-1", "rev-2") == []
    assert store.get(first.evaluation_id) == first
    assert "Peer 192.0.2.2 Idle" not in (tmp_path / "test_eval.db").read_bytes().decode("latin1")


def test_store_rejects_step_mismatch(tmp_path):
    store = EvaluationStore(tmp_path / "test_eval.db")
    source = sample()
    result = evaluate_test(source.model_copy(update={"captures": []}))
    with pytest.raises(ValueError, match="does not belong"):
        store.save(source, result.model_copy(update={"step_uid": "other"}))


def test_human_review_is_append_only_and_bound_to_source_revision(tmp_path):
    store = EvaluationStore(tmp_path / "test_eval.db")
    source = sample()
    result = evaluate_test(source.model_copy(update={"captures": []}))
    saved = store.save(source, result)
    first = store.append_review(saved.evaluation_id, cr_id="CR-TEST", source_revision="rev-1",
                                decision="REJECT", actor="Engineer", reason="Wrong node interpretation")
    second = store.append_review(saved.evaluation_id, cr_id="CR-TEST", source_revision="rev-1",
                                 decision="ACCEPT", actor="Engineer", reason="Checked the full capture")
    reviews = store.reviews_for_revision("CR-TEST", "rev-1")[saved.evaluation_id]
    assert {item.review_id for item in reviews} == {first.review_id, second.review_id}
    assert store.get(saved.evaluation_id).result == result
    assert store.reviews_for_revision("CR-TEST", "old") == {}
    with pytest.raises(ValueError, match="current CR revision"):
        store.append_review(saved.evaluation_id, cr_id="CR-TEST", source_revision="old",
                            decision="ACCEPT", actor="Engineer", reason="Stale review")


def test_checklist_bridge_keeps_source_and_drops_template_node():
    record = {
        "purpose_type": "CHECKLIST", "uid": "test-123", "source": "Sheet1!5",
        "source_refs": {"expected": "Sheet1!F5"},
        "step": "Trước tác động", "action": "Đăng nhập GatePro", "command": "Mở GatePro Client",
        "expected": "Chạy được GatePro", "node": "Node mạng thực hiện",
        "test_phase": "UNKNOWN",
    }
    source = from_checklist_record(record, cr_id="CR-1", source_revision="v1", captures=[])
    assert source.step_uid == "test-123"
    assert source.expected_source == "Sheet1!F5"
    assert source.action == "Đăng nhập GatePro"
    assert source.step == "Trước tác động"
    assert source.node is None
    with pytest.raises(ValueError, match="no concrete"):
        from_checklist_record({**record, "expected": "Kết quả mong muốn"},
                              cr_id="CR-1", source_revision="v1", captures=[])


def test_checklist_workflow_stores_inconclusive_when_evidence_is_missing(tmp_path):
    store = EvaluationStore(tmp_path / "test_eval.db")
    record = {"purpose_type": "CHECKLIST", "uid": "test-123", "source": "Sheet1!5",
              "expected_source": "Sheet1!F5", "action": "Kiểm tra",
              "command": "show version", "expected": "Không có lỗi", "node": "PE-01"}
    saved = evaluate_checklist_record(record, cr_id="CR-1", source_revision="v1",
                                      captures=[], store=store)
    assert saved.result.verdict == "INCONCLUSIVE"
    assert store.for_step("CR-1", "test-123", "v1") == [saved]


@pytest.mark.parametrize("kwargs,status", [
    ({"exit_code": 0}, "COMPLETE"),
    ({"exit_code": 1}, "COMPLETE"),
    ({"exit_code": None, "timed_out": True}, "TIMEOUT"),
    ({"exit_code": 255, "transport_error": True}, "TRANSPORT_ERROR"),
])
def test_ssh_result_adapter_preserves_collection_state(kwargs, status):
    capture = from_ssh_result(
        capture_id="capture-1", source_ref="run-1", node="PE-01",
        command="show version", stdout="output", stderr="", captured_at=datetime.now(timezone.utc),
        **kwargs,
    )
    assert capture.collection_status == status
    assert capture.complete


def test_oversized_ssh_output_is_marked_incomplete():
    capture = from_ssh_result(
        capture_id="large", source_ref="run-2", node="PE-01", command="show log",
        stdout="x" * 32001, stderr="", exit_code=0,
        captured_at=datetime.now(timezone.utc),
    )
    assert len(capture.text) == 32000
    assert not capture.complete


def test_empty_ssh_output_is_not_decisive():
    capture = from_ssh_result(
        capture_id="empty", source_ref="run-3", node="PE-01", command="show version",
        stdout="", stderr="", exit_code=0, captured_at=datetime.now(timezone.utc),
    )
    assert not capture.complete
