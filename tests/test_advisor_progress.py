from datetime import datetime, timezone
import sqlite3

import pytest

from app.advisor.models import AdvisoryCreateRequest, BOSnapshot
from app.advisor.progress import LeaseLost, ProgressReporter
from app.advisor.store import AdvisorStore
from tests.test_advisor_api import snapshot


def queued(tmp_path, stages=None):
    store = AdvisorStore(tmp_path / 'advisor.db')
    source = BOSnapshot.model_validate(snapshot())
    store.put_snapshot(source, 'source-hash')
    request = AdvisoryCreateRequest(snapshot_id=source.snapshot_id, expected_source_revision=source.source_revision, **({"stages": stages} if stages is not None else {}))
    job, _ = store.enqueue_job(request, 'test-progress-key', 'request-hash')
    row = store.claim_job('owner-a')
    return store, job.job_id, row


def test_progress_is_durable_ordered_paginated_and_redacted(tmp_path):
    store, job_id, row = queued(tmp_path)
    reporter = ProgressReporter(store, job_id, 'owner-a', row['attempts'])
    reporter.start('MOP', 'Bắt đầu kiểm tra')
    reporter.emit('MOP', 'api_key=do-not-display Bearer do-not-display', level='WARN')
    reporter.finish('MOP', 'Thiếu dữ liệu', 'NOT_EVALUABLE')
    # Opening a new store simulates a reader after restart.
    restored = AdvisorStore(store.path)
    page = restored.events(job_id, limit=2)
    assert len(page) == 2
    assert 'do-not-display' not in page[1]['message']
    tail = restored.events(job_id, page[-1]['seq'])
    assert len(tail) == 1
    assert tail[0]['seq'] > page[-1]['seq']
    progress = next(item for item in restored.get_job(job_id).progress if item['step'] == 'MOP')
    assert progress['status'] == 'COMPLETE'
    assert progress['outcome'] == 'NOT_EVALUABLE'
    assert progress['started_at'] and progress['finished_at']
    assert len(restored.get_job(job_id).progress) == 7


def test_expired_worker_cannot_renew_or_write_after_reclaim(tmp_path):
    store, job_id, row = queued(tmp_path)
    assert store.renew_lease(job_id, 'owner-a', row['attempts'])
    with sqlite3.connect(store.path) as db:
        db.execute('UPDATE advisory_jobs SET lease_until=? WHERE job_id=?', ('2000-01-01T00:00:00+00:00', job_id))
    assert not store.renew_lease(job_id, 'owner-a', row['attempts'])
    newer = store.claim_job('owner-b')
    assert newer['attempts'] == 2
    with pytest.raises(LeaseLost):
        ProgressReporter(store, job_id, 'owner-a', row['attempts']).start('MOP', 'stale')
    with pytest.raises(LeaseLost):
        store.fail_owned(job_id, 'owner-a', row['attempts'], 'STALE')
    ProgressReporter(store, job_id, 'owner-b', newer['attempts']).start('MOP', 'new attempt')
    assert store.events(job_id)[-1]['attempt'] == 2


def test_terminal_failure_marks_unstarted_dependencies_blocked(tmp_path):
    store, job_id, row = queued(tmp_path)
    ProgressReporter(store, job_id, 'owner-a', 1).start('INTAKE', 'start')
    store.fail_owned(job_id, 'owner-a', 1, 'InvalidSnapshot', max_attempts=1)
    job = store.get_job(job_id)
    assert job.status == 'FAILED'
    assert job.progress[0]['status'] == 'FAILED'
    assert all(item['status'] == 'BLOCKED' for item in job.progress[1:])


def test_reclaimed_worker_restores_checkpoint_before_provider_call(tmp_path, monkeypatch):
    import time
    from app.advisor.worker import AdvisorWorker
    from app.advisor.service import AdvisorService
    from app.intake.models import LLMParseResult
    monkeypatch.setenv('LLM_API_KEY', '')
    store, job_id, first = queued(tmp_path, stages=['LINT', 'CAB_RULES', 'LLM'])
    # Simulate a crash after a provider chunk checkpoint.
    reporter = ProgressReporter(store, job_id, 'owner-a', first['attempts'])
    reporter.cached('MOP', 'llm-chunk-1', lambda: {'annotations': []})
    with sqlite3.connect(store.path) as db:
        db.execute('UPDATE advisory_jobs SET lease_until=? WHERE job_id=?', ('2000-01-01T00:00:00+00:00', job_id))

    def annotate(commands, progress=None, cache=None):
        def must_not_call_provider():
            raise AssertionError('Completed provider chunk must not run again')
        assert cache('llm-chunk-1', must_not_call_provider) == {'annotations': []}
        return LLMParseResult(status='PARTIAL', total_steps=len(commands), annotated_steps=0, annotations=[], warnings=[])

    monkeypatch.setattr('app.advisor.service.annotate_package_steps', annotate)
    monkeypatch.setattr('app.advisor.service.summarize', lambda *a, **kw: {'status': 'NOT_EVALUABLE', 'items': [], 'reasons': ['QA']})
    worker = AdvisorWorker(store, AdvisorService())
    worker.start()
    deadline = time.monotonic() + 5
    try:
        while store.get_job(job_id).status in {'QUEUED', 'RUNNING'} and time.monotonic() < deadline:
            time.sleep(.02)
        assert store.get_job(job_id).status == 'COMPLETE'
        assert store.get_job(job_id).attempts == 2
        assert any(event['code'] == 'CHECKPOINT_RESTORED' for event in store.events(job_id))
    finally:
        worker.stop()


def test_worker_renews_lease_during_slow_provider_call(tmp_path, monkeypatch):
    import time
    from app.advisor.worker import AdvisorWorker
    from app.advisor.service import AdvisorService
    from app.intake.models import LLMParseResult
    monkeypatch.setenv('LLM_API_KEY', '')
    store, job_id, _ = queued(tmp_path, stages=['LLM'])
    with sqlite3.connect(store.path) as db:
        db.execute('UPDATE advisory_jobs SET lease_until=? WHERE job_id=?', ('2000-01-01T00:00:00+00:00', job_id))
    renewed=[]
    original=store.renew_lease
    def renew(*args, **kwargs):
        with store._connect() as db:
            before=db.execute('SELECT lease_until FROM advisory_jobs WHERE job_id=?',(job_id,)).fetchone()[0]
        result=original(*args, **kwargs)
        with store._connect() as db:
            after=db.execute('SELECT lease_until FROM advisory_jobs WHERE job_id=?',(job_id,)).fetchone()[0]
        renewed.append((result,before,after))
        return result
    monkeypatch.setattr(store,'renew_lease',renew)
    def annotate(commands, **kwargs):
        time.sleep(5.3)
        return LLMParseResult(status='PARTIAL',total_steps=len(commands),annotated_steps=0,annotations=[],warnings=[])
    monkeypatch.setattr('app.advisor.service.annotate_package_steps',annotate)
    worker=AdvisorWorker(store,AdvisorService());worker.start()
    try:
        deadline=time.monotonic()+12
        while store.get_job(job_id).status in {'QUEUED','RUNNING'} and time.monotonic()<deadline:
            time.sleep(.05)
        assert store.get_job(job_id).status=='COMPLETE'
        assert renewed and renewed[0][0]
        assert datetime.fromisoformat(renewed[0][2])>datetime.fromisoformat(renewed[0][1])
    finally:
        worker.stop()


def test_disabled_step_records_terminal_time(tmp_path):
    store, job_id, row = queued(tmp_path)
    reporter=ProgressReporter(store,job_id,'owner-a',row['attempts'])
    reporter.start('IMPACT','Bắt đầu')
    reporter.finish('IMPACT','Không yêu cầu','DISABLED')
    item=next(s for s in store.get_job(job_id).progress if s['step']=='IMPACT')
    assert item['status']=='SKIPPED' and item['finished_at']


def test_pool_does_not_block_small_job_behind_large_job(tmp_path, monkeypatch):
    import threading
    from app.advisor.worker import AdvisorWorker
    from app.advisor.models import AdvisoryCreateRequest, BOSnapshot
    from app.advisor.service import AdvisorService
    from tests.test_advisor_api import snapshot
    monkeypatch.setenv('LLM_API_KEY','')
    store=AdvisorStore(tmp_path/'pool.db');source=BOSnapshot.model_validate(snapshot());store.put_snapshot(source, 'source-hash')
    entered=threading.Event();release=threading.Event()
    class BlockingService(AdvisorService):
        def evaluate(self, snapshot, request, request_hash, progress=None):
            if request_hash=='large':
                entered.set();assert release.wait(5)
            return super().evaluate(snapshot,request,request_hash,progress=progress)
    request=AdvisoryCreateRequest(snapshot_id=source.snapshot_id,expected_source_revision=source.source_revision,stages=['LINT'])
    large,_=store.enqueue_job(request,'large','large');small,_=store.enqueue_job(request,'small','small')
    worker=AdvisorWorker(store,BlockingService(),concurrency=2);worker.start()
    try:
        assert entered.wait(2)
        import time
        deadline=time.monotonic()+3
        while store.get_job(small.job_id).status!='COMPLETE' and time.monotonic()<deadline:time.sleep(.02)
        assert store.get_job(small.job_id).status=='COMPLETE'
        assert store.get_job(large.job_id).status=='RUNNING'
    finally:release.set();worker.stop()


def test_progress_access_filter_preserves_errors_and_mutations():
    from app.advisor.logging import is_progress_poll
    path='/api/crs/CR_TEST/autocab/jobs/job-test/events?after_seq=0&limit=100'
    assert is_progress_poll('GET',path,200)
    assert not is_progress_poll('GET',path,500)
    assert not is_progress_poll('POST',path,200)
    assert not is_progress_poll('GET','/api/health',200)
