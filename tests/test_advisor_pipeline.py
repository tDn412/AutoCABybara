from pathlib import Path

import httpx
import pytest
from pydantic import ValidationError

from app.advisor.coordination import OfflineCoordination, evaluate_coordination
from app.advisor.llm import post_json, summarize
from app.advisor.models import BOSnapshot
from app.advisor.policy import retrieve_policy
from tests.test_advisor_api import snapshot


def schedule(complete=False):
    return OfflineCoordination.model_validate({'source':'CAB schedule export','version':'v1','scope':'HN tonight','coverage_complete':complete,
      'records':[{'cr_id':cr,'start_at':start,'end_at':end,'targets':['PE-01'],'services':['Internet'],'evidence_refs':[cr+':schedule']} for cr,start,end in [
      ('CR_TEST_001','2026-09-30T23:00:00+07:00','2026-10-01T01:00:00+07:00'),
      ('CR_OTHER','2026-10-01T00:30:00+07:00','2026-10-01T02:00:00+07:00'),
      ('CR_AFTER','2026-10-01T01:00:00+07:00','2026-10-01T02:00:00+07:00')]]})


def test_schedule_conflict_is_grounded_and_scope_is_explicit():
    result=evaluate_coordination('CR_TEST_001',schedule())
    assert result['status']=='PARTIAL'
    assert [c['cr_id'] for c in result['conflicts']]==['CR_OTHER']
    assert result['conflicts'][0]['evidence_refs']==['CR_TEST_001:schedule','CR_OTHER:schedule']
    assert evaluate_coordination('CR_MISSING',schedule())['status']=='NOT_EVALUABLE'
    assert evaluate_coordination('CR_TEST_001',None)['status']=='NOT_EVALUABLE'
    assert evaluate_coordination('CR_TEST_001',schedule(True))['status']=='COMPLETE'


def test_schedule_rejects_ambiguous_time_and_missing_evidence():
    data=schedule().model_dump(mode='json')
    data['records'][0]['start_at']='2026-09-30T23:00:00'
    with pytest.raises(ValidationError):OfflineCoordination.model_validate(data)
    data=schedule().model_dump(mode='json');data['records'][0]['evidence_refs']=[]
    with pytest.raises(ValidationError):OfflineCoordination.model_validate(data)


def test_policy_citations_match_source_and_change_with_document(tmp_path):
    path=tmp_path/'policy.md'
    path.write_text('# Quy định\n## Phần Kiểm Soát Cốt Lõi\nKiểm tra rollback chung.\n## IP Intranet\nFW phải test dịch vụ.\n')
    source=snapshot();source['cr']['title']='IP Intranet FW'
    result=retrieve_policy(BOSnapshot.model_validate(source),{},path)
    assert result['status']=='PARTIAL'
    assert result['clauses']
    lines=path.read_text().splitlines()
    for clause in result['clauses']:
        assert clause['text']=='\n'.join(lines[clause['start']-1:clause['end']])
    first=result['source_hash'];path.write_text(path.read_text()+'Thêm yêu cầu.\n')
    assert retrieve_policy(BOSnapshot.model_validate(source),{},path)['source_hash']!=first
    assert retrieve_policy(BOSnapshot.model_validate(source),{},tmp_path/'missing')['status']=='NOT_EVALUABLE'


@pytest.mark.parametrize('code,expected',[ (503,3),(429,3),(401,1),(403,1)])
def test_llm_retry_is_bounded_and_auth_errors_are_not_retried(monkeypatch,code,expected):
    calls=[];logs=[]
    monkeypatch.setattr('app.advisor.llm.time.sleep',lambda _:None)
    def handle(request):
        calls.append(request)
        return httpx.Response(code,json={'error':'provider error'})
    with httpx.Client(transport=httpx.MockTransport(handle)) as client:
        with pytest.raises(httpx.HTTPStatusError):
            post_json(client,'https://provider.invalid/v1/chat/completions',headers={},payload={},progress=lambda message,level:logs.append(message))
    assert len(calls)==expected
    assert len(logs)==expected


def test_summary_discards_unknown_citations_and_nonmatching_quotes(monkeypatch):
    monkeypatch.setenv('LLM_MODEL_NAME','test');monkeypatch.setenv('LLM_API_KEY','test-not-a-secret')
    response=httpx.Response(200,json={'choices':[{'message':{'content':'{"items":[{"text":"Bổ sung rollback","source_ref":"known","evidence_quote":"rollback"},{"text":"Invented","source_ref":"missing","evidence_quote":"x"},{"text":"Wrong quote","source_ref":"known","evidence_quote":"not present"}]}'}}]})
    monkeypatch.setattr('app.advisor.llm.post_json',lambda *a,**kw:response)
    result=summarize([{'source_ref':'known','text':'Thiếu rollback'}])
    assert len(result['items'])==1
    assert result['items'][0]['source_ref']=='known'


def test_llm_timeout_retries_without_discarding_error_context(monkeypatch):
    calls=[];logs=[]
    monkeypatch.setattr('app.advisor.llm.time.sleep',lambda _:None)
    def handle(request):
        calls.append(request)
        raise httpx.ReadTimeout('provider timeout',request=request)
    with httpx.Client(transport=httpx.MockTransport(handle)) as client:
        with pytest.raises(httpx.ReadTimeout):
            post_json(client,'https://provider.invalid/v1/chat/completions',headers={},payload={},progress=lambda message,level:logs.append(message))
    assert len(calls)==3
    assert all('TIMEOUT_OR_CONNECTION' in message for message in logs)
