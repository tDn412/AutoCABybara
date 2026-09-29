from app.advisor.models import AdvisoryCreateRequest, BOSnapshot
from app.advisor.service import AdvisorService
from app.intake.models import LLMParseResult, LLMStepAnnotation

from tests.test_advisor_api import snapshot


def test_llm_annotations_are_suggestions_bound_to_step_uid(monkeypatch):
    seen = {}

    def fake_annotate(commands):
        seen["refs"] = [item["source_ref"] for item in commands]
        return LLMParseResult(
            status="PARTIAL", model="test-model", total_steps=len(commands), annotated_steps=1,
            annotations=[LLMStepAnnotation(
                source_ref="step-a", action_kind="HEALTH_CHECK", phase_suggestion="PRE_CHECK",
                action_description="Kiểm tra phiên bản thiết bị", confidence=0.8,
                evidence_quote="show version",
            )],
            warnings=["Các bước còn lại chưa được chú giải."],
        )

    monkeypatch.setattr("app.advisor.service.annotate_package_steps", fake_annotate)
    request = AdvisoryCreateRequest(
        snapshot_id=snapshot()["snapshot_id"], expected_source_revision="revision-1", stages=["LLM"],
    )
    result = AdvisorService().evaluate(BOSnapshot.model_validate(snapshot()), request, "request-hash")
    assert set(seen["refs"]) == {"step-a", "step-b", "step-c", "step-d"}
    stage = next(item for item in result.stages if item.stage == "LLM")
    assert stage.status == "PARTIAL"
    finding = next(item for item in result.findings if item.origin == "AUTOCAB_LLM")
    assert finding.step_uid == "step-a"
    assert finding.evidence_refs == ["step-a", "Check Before Change!E4"]
