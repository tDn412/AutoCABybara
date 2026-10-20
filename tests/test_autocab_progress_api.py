import json
import time

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.advisor.service import AdvisorService
from app.advisor.store import AdvisorStore
from app.advisor.worker import AdvisorWorker
from app.api import cab_common, cab_compat
from app.cr.repository import CRRepository
from tests.test_advisor_api import snapshot


@pytest.fixture
def portal(tmp_path,monkeypatch):
    monkeypatch.setattr(cab_common,'_DATA_DIR',tmp_path)
    monkeypatch.setenv('LLM_API_KEY','')
    source=snapshot()
    detail={'snapshot':source,'autocab':{'review':{'revision':0,'fields':{},'steps':{},'effects':{}}}}
    monkeypatch.setattr(cab_common,'_build_detail',lambda *args:detail)
    monkeypatch.setattr(cab_common,'_job_freshness',lambda *args:(detail['snapshot'],detail['autocab']['review']))
    app=FastAPI();app.include_router(cab_compat.router)
    repo=CRRepository(tmp_path/'autocab.db');app.state.cr_repository=repo
    repo.upsert_cr(source['source_cr_id'],'LOCAL_FOLDER',source['source_cr_id'])
    repo.save_source_snapshot(source)
    store=AdvisorStore(tmp_path/'advisor.db');app.state.advisor_store=store
    worker=AdvisorWorker(store,AdvisorService());worker.start();app.state.advisor_worker=worker
    with TestClient(app,headers={'Host':'127.0.0.1:8000','X-CAB-Demo':'1'}) as client:
        yield client,store,detail
    worker.stop()


def create(client):
    response=client.post('/api/crs/CR_TEST_001/autocab/jobs',json={'source_revision':'revision-1'})
    assert response.status_code in (200,202)
    return response.json()


def completed(client,job):
    until=time.monotonic()+5
    while job['status'] in {'QUEUED','RUNNING'} and time.monotonic()<until:
        time.sleep(.02)
        job=client.get('/api/crs/CR_TEST_001/autocab/jobs/'+job['job_id']).json()
    assert job['status']=='COMPLETE'
    return job


def test_events_replay_export_foreign_cr_and_stale_revision(portal):
    client,store,detail=portal
    job=completed(client,create(client));base='/api/crs/CR_TEST_001/autocab/jobs/'+job['job_id']
    assert len(job['progress'])==8
    assert job['advisory']['policy_evaluation']['clauses']
    page=client.get(base+'/events?limit=2').json()
    assert len(page['events'])==2 and page['has_more']
    tail=client.get(base+'/events?after_seq='+str(page['next_seq'])).json()
    assert tail['events'][0]['seq']>page['next_seq']
    assert tail['events'][-1]['code']=='JOB_COMPLETED'
    assert client.get(base+'/events?limit=9999').status_code==422
    export=client.get(base+'/log-export')
    assert export.status_code==200 and 'JOB_COMPLETED' in export.text
    assert client.get('/api/crs/FOREIGN/autocab/jobs/'+job['job_id']+'/events').status_code==404
    assert client.get('/api/crs/FOREIGN/autocab/jobs/'+job['job_id']+'/log-export').status_code==404
    history=client.get('/api/crs/CR_TEST_001/autocab/jobs').json()['jobs']
    assert history[0]['job_id']==job['job_id']
    detail['snapshot']['source_revision']='revision-2'
    assert client.get(base).json()['stale'] is True


def test_deliberate_rerun_preserves_previous_execution(portal):
    client,store,_=portal
    first=completed(client,create(client))
    assert create(client)['job_id']==first['job_id']
    second=client.post('/api/crs/CR_TEST_001/autocab/jobs',json={'source_revision':'revision-1','rerun':True}).json()
    second=completed(client,second)
    assert second['job_id']!=first['job_id']
    assert second['advisory']['advisory_id']!=first['advisory']['advisory_id']
    assert len(client.get('/api/crs/CR_TEST_001/autocab/jobs').json()['jobs'])==2


def test_duplicate_rerun_keys_reuse_active_job(portal):
    client,store,_=portal
    client.app.state.advisor_worker.stop()
    store_job=create(client)
    # Direct store enqueue covers racing requests without needing HTTP timing.
    with store._connect() as db:
        job=db.execute('SELECT request_payload,request_hash FROM advisory_jobs WHERE job_id=?',(store_job['job_id'],)).fetchone()
    from app.advisor.models import AdvisoryCreateRequest
    request=AdvisoryCreateRequest.model_validate_json(job['request_payload'])
    assert store.get_job(store_job['job_id']).status == 'QUEUED'
    duplicate,reused=store.enqueue_job(request,'different-idempotency-key',job['request_hash'])
    assert reused and duplicate.job_id==store_job['job_id']


def test_malformed_confirmation_returns_validation_error(portal):
    client,store,detail=portal
    response=client.post('/api/crs/CR_TEST_001/autocab/corrections',json={'snapshot_id':detail['snapshot']['snapshot_id'],'kind':'FIELD_CONFIRM','target':'domain','value':None})
    assert response.status_code==422


def test_portal_review_schema_matches_confirmable_fields(portal):
    client,store,detail=portal
    from app.rules.cab_models import CREvaluationRequest
    response=client.get('/api/autocab/review-schema')
    assert response.status_code==200
    assert set(response.json()['schema']['properties'])==set(CREvaluationRequest.model_fields)
    assert 'ROLLBACK' in response.json()['groups']


def test_default_job_skips_per_step_llm_labels(portal):
    """Per-step LLM phase labels are not part of the default evaluation; the rule stages still run."""
    client,store,_=portal
    client.app.state.advisor_worker.stop()
    job=create(client)
    with store._connect() as db:
        row=db.execute('SELECT request_payload FROM advisory_jobs WHERE job_id=?',(job['job_id'],)).fetchone()
    stages=json.loads(row['request_payload'])['stages']
    assert 'LLM' not in stages
    assert {'LINT','CAB_RULES','IMPACT','AI_REVIEW'} <= set(stages)
