import json
import httpx
import pytest
from pydantic import ValidationError
from app.advisor.models import AdvisoryFinding
from app.advisor.review_analysis import contextualize,review_groups,summary_sources
from app.advisor.topology import OfflineTopology
from app.advisor.coordination import evaluate_coordination
from app.parsers.package_llm import annotate_package_steps
from tests.test_advisor_pipeline import schedule


def test_llm_covers_all_396_steps_including_rollback(monkeypatch):
    monkeypatch.setenv('LLM_API_KEY','fixture-key');monkeypatch.setenv('LLM_MODEL_NAME','fixture');monkeypatch.setenv('LLM_BASE_URL','https://fixture.invalid/v1')
    calls=[]
    def post(self,url,**kwargs):
        steps=json.loads(kwargs['json']['messages'][1]['content'])['steps'];calls.extend(x['source_ref'] for x in steps)
        items=[{'source_ref':s['source_ref'],'action_kind':'HEALTH_CHECK','phase_suggestion':'ROLLBACK' if s['rule_phase']=='rollback' else 'PRE_CHECK','action_description':'Review source','confidence':0.8,'evidence_quote':s['command']} for s in steps]
        return httpx.Response(200,json={'choices':[{'message':{'content':json.dumps({'annotations':items})}}]},request=httpx.Request('POST',url))
    monkeypatch.setattr(httpx.Client,'post',post)
    steps=[{'source_ref':str(i),'phase':'rollback' if i>=285 else 'before','command':'show version','description':'','expected_output':''} for i in range(396)]
    r=annotate_package_steps(steps)
    assert r.status=='COMPLETE' and r.annotated_steps==396
    # chunks are sent in parallel, so order is not fixed; every step must be sent exactly once
    assert len(calls)==len(set(calls))==396 and set(calls)=={str(i) for i in range(396)}


def test_context_control_does_not_hide_commit_or_save():
    steps=[{'uid':'config','node':'FW','phase':'before','command':'config global'}, {'uid':'set','node':'FW','phase':'before','command':'set hostname x'}, {'uid':'end','node':'FW','phase':'before','command':'end'}, {'uid':'save','node':'FW','phase':'before','command':'save force'}]
    f=[AdvisoryFinding(id=s['uid'],origin='BO_RULE',code='WRITE_IN_CHECK',severity='HIGH',title='Write',detail=s['command'],step_uid=s['uid']) for s in steps if s['uid']!='set']
    contextualize(f,[{'steps':steps}])
    assert [x.severity for x in f]==['WARNING','HIGH','HIGH']


def test_saving_config_or_stating_no_rollback_is_not_a_blocker():
    steps=[{'uid':'show','node':'SW','phase':'before','command':'show version'},
           {'uid':'copy','node':'SW','phase':'before','command':'copy running-config startup-config'},
           {'uid':'wr','node':'SW','phase':'after','command':'write memory'},
           {'uid':'rb','node':'SW','phase':'rollback','command':'Action kiểm tra không có rollback'},
           {'uid':'gap','node':'SW','phase':'change','command':'ip route <IP> 255.255.255.0 1.1.1.1'}]
    f=[AdvisoryFinding(id=u,origin='BO_RULE',code='WRITE_IN_CHECK',severity='HIGH',title='Write',detail='x',step_uid=u) for u in ('copy','wr')]
    f+=[AdvisoryFinding(id=u,origin='BO_RULE',code='INCOMPLETE_STEP',severity='HIGH',title='Incomplete',detail='expected',step_uid=u) for u in ('rb','gap')]
    contextualize(f,[{'steps':steps}])
    assert [x.severity for x in f]==['INFO','INFO','INFO','HIGH']   # an empty cell in a change step still blocks


def test_grouping_retains_every_evidence_and_summary_categories():
    f=[AdvisoryFinding(id=str(i),origin='BO_RULE',code='SAVE',severity='HIGH',title='Save',detail='save force',step_uid=str(i),evidence_refs=[f'sheet:{i}']) for i in range(3)]
    groups=review_groups(f)
    assert len(groups)==1 and groups[0]['count']==3 and len(groups[0]['evidence_refs'])==3
    from app.advisor.models import StageResult
    sources=summary_sources(f,[StageResult(stage='IMPACT',status='NOT_EVALUABLE',reasons=['Missing inventory'])],[])
    assert [s['source_ref'] for s in sources]==['0','stage:IMPACT']


def test_topology_metadata_and_scope_validation():
    with pytest.raises(ValidationError):OfflineTopology(source=' ',version='v1')
    with pytest.raises(ValidationError):OfflineTopology(source='LLD',version='v1',coverage_complete=True)


def test_coordination_shared_dependency_is_evidence_bound():
    s=schedule();s.records[0].targets=['A'];s.records[1].targets=['B'];s.records[0].services=[];s.records[1].services=[]
    t=OfflineTopology(source='LLD fixture',version='1',assets=[{'id':n,'name':n,'confirmed':True,'evidence_refs':['LLD:'+n]} for n in ['A','B','service']],dependencies=[{'provider':n,'consumer':'service','confirmed':True,'evidence_refs':['LLD:'+n+'-service']} for n in ['A','B']])
    result=evaluate_coordination('CR_TEST_001',s,t)
    assert result['conflicts'][0]['shared_dependencies']==['service']
    assert 'LLD:A-service' in result['conflicts'][0]['evidence_refs']
    for edge in t.dependencies:edge.confirmed=False
    assert not evaluate_coordination('CR_TEST_001',s,t)['conflicts']


def test_domain_candidate_requires_explicit_confirmation():
    from app.compat.bo_canonical import review_suggestions
    from app.advisor.cab_adapter import evaluate_confirmed_fields
    from tests.test_advisor_api import snapshot
    source=snapshot();source['cr']['id']='CR_NORMAL_IP_20025404408'
    suggestions=review_suggestions(source)
    assert suggestions['domain']['state']=='INFERRED'
    assert all(g['status']=='NOT_EVALUABLE' for g in evaluate_confirmed_fields(suggestions)['groups'])
    record={**suggestions['domain'],'state':'CONFIRMED'}
    groups=evaluate_confirmed_fields({'domain':record})['groups']
    assert next(g for g in groups if g['group']=='OCS_CHECKLIST')['status']=='NOT_APPLICABLE'
    # rollback SLAs exist only for IT systems, so an IP CR needs no rollback duration
    assert next(g for g in groups if g['group']=='ROLLBACK')['status']=='NOT_APPLICABLE'
    assert next(g for g in groups if g['group']=='DAYTIME')['questions']==['Thời gian bắt đầu và kết thúc tác động (T1, T3)']
