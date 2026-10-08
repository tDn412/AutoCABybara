from app.advisor.models import AdvisoryCreateRequest, BOSnapshot
from app.advisor.service import AdvisorService
from app.intake.models import LLMParseResult, LLMStepAnnotation

from tests.test_advisor_api import snapshot


def test_llm_annotations_are_suggestions_bound_to_step_uid(monkeypatch):
    monkeypatch.setenv("LLM_API_KEY", "")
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


def test_llm_failure_keeps_independent_impact_evaluation(monkeypatch):
    monkeypatch.setenv('LLM_API_KEY', '')
    monkeypatch.setattr('app.advisor.service.annotate_package_steps', lambda commands: LLMParseResult(
        status='FAILED',total_steps=len(commands),annotated_steps=0,annotations=[],warnings=['HTTP 503']))
    request=AdvisoryCreateRequest(snapshot_id=snapshot()['snapshot_id'],expected_source_revision='revision-1',stages=['LLM','IMPACT'],
        topology={'source':'offline fixture','version':'v1','assets':[{'id':'pe','name':'PE-01','ip':'10.0.0.1','confirmed':True,'evidence_refs':['inventory:1']}]},
        confirmed_effects={'step-b':{'state':'CONFIRMED','value':'NODE_UNAVAILABLE','evidence_refs':['mop:step-b']}})
    result=AdvisorService().evaluate(BOSnapshot.model_validate(snapshot()),request,'request-hash')
    assert next(s for s in result.stages if s.stage=='LLM').status=='FAILED'
    assert next(s for s in result.stages if s.stage=='IMPACT').status=='PARTIAL'
    assert any('bao phủ' in reason for reason in next(s for s in result.stages if s.stage=='IMPACT').reasons)
    assert result.impact_evaluation
    assert result.status=='PARTIAL'


def test_summary_prioritizes_critical_evidence_over_parser_noise(monkeypatch):
    monkeypatch.setenv('LLM_API_KEY','')
    seen={}
    source=snapshot()
    source['parsed']['scripts'][0]['findings']=[{'id':f'noise-{i}','code':'NOISE','severity':'INFO','title':'Parser note','detail':'Source note'} for i in range(20)]
    source['parsed']['scripts'][0]['findings'].append({'id':'critical','code':'CRITICAL_RISK','severity':'CRITICAL','title':'Rủi ro nghiêm trọng','detail':'Cần BO rà soát bằng chứng'})
    monkeypatch.setattr('app.advisor.service.annotate_package_steps',lambda commands: LLMParseResult(status='UNAVAILABLE',total_steps=len(commands),annotated_steps=0,annotations=[],warnings=[]))
    def summarize(evidence,**kwargs):
        seen['evidence']=evidence
        return {'status':'COMPLETE','items':[],'reasons':[]}
    monkeypatch.setattr('app.advisor.service.summarize',summarize)
    request=AdvisoryCreateRequest(snapshot_id=source['snapshot_id'],expected_source_revision='revision-1',stages=['LLM'])
    result=AdvisorService().evaluate(BOSnapshot.model_validate(source),request,'request-hash')
    assert seen['evidence'][0]['source_ref'].endswith(':critical')
    assert result.summary['severity_counts']=={'INFO':20,'CRITICAL':1}
