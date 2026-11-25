"""Exercise the BO HTTP facade against the real advisor API and worker, offline."""
import importlib

import pytest
import json
import sys
import threading
import time
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from fastapi.testclient import TestClient
from app.advisor_main import app
from app.intake.models import LLMParseResult, LLMStepAnnotation


def test_bo_confirm_review_topology_export_restart(tmp_path, monkeypatch):
    # Legacy CAB Studio server (cab_mock), kept outside the repo next to it; skip when absent.
    bo_path = Path(__file__).resolve().parents[3] / 'cab-assistant' / 'cab_mock'
    if not (bo_path / 'server.py').is_file():
        pytest.skip('legacy cab_mock server not available at ' + str(bo_path))
    monkeypatch.syspath_prepend(str(bo_path))
    server = importlib.import_module('server')
    adapter = importlib.import_module('autocab_adapter')
    monkeypatch.setattr(server, 'DATA', tmp_path / 'bo')
    monkeypatch.setenv('AUTOCAB_ADVISOR_DB', str(tmp_path / 'advisor.db'))
    monkeypatch.setenv('AUTOCAB_ADVISOR_TOKEN', 'workflow-test-token')
    monkeypatch.setenv('AUTOCAB_ADVISOR_URL', 'http://test-advisor')
    monkeypatch.setenv('LLM_API_KEY', '')
    def annotate(commands, progress=None, cache=None):
        return LLMParseResult(status='COMPLETE', total_steps=len(commands), annotated_steps=len(commands),
            annotations=[LLMStepAnnotation(source_ref=c['source_ref'], action_kind='OTHER',
                action_description='Review command', evidence_quote=c['command'], confidence=0.5) for c in commands])
    monkeypatch.setattr('app.advisor.service.annotate_package_steps', annotate)
    server.initialize()
    with TestClient(app) as advisor:
        headers = {'Authorization': 'Bearer workflow-test-token'}
        def post(path, payload, extra_headers=None):
            response = advisor.post(path, json=payload, headers={**headers, **(extra_headers or {})})
            if response.status_code in (400, 422):
                raise ValueError(str(response.json()))
            if response.status_code >= 400:
                raise adapter.AutoCABUnavailable(str(response.json()))
            return response.json()
        def get(path):
            response = advisor.get(path, headers=headers)
            response.raise_for_status()
            return response.json()
        monkeypatch.setattr(adapter, '_request', post)
        monkeypatch.setattr(adapter, '_get', get)
        http = server.ThreadingHTTPServer(('127.0.0.1', 0), server.Handler)
        thread = threading.Thread(target=http.serve_forever, daemon=True)
        thread.start()
        base = f'http://127.0.0.1:{http.server_port}'
        cr = '/api/crs/CR-DEMO-002'
        def call(path, payload=None):
            req = Request(base + path, data=json.dumps(payload).encode() if payload is not None else None,
                          headers={'Content-Type': 'application/json', 'X-CAB-Demo': '1'})
            try:
                with urlopen(req, timeout=20) as response:
                    return response.status, json.load(response)
            except HTTPError as response:
                return response.code, json.load(response)
        try:
            _, detail = call(cr)
            snapshot = detail['snapshot']
            revision = 0
            def correct(kind, target, value, expected=None):
                nonlocal revision
                status, response = call(cr + '/autocab/corrections', {
                    'snapshot_id': snapshot['snapshot_id'], 'expected_revision': revision if expected is None else expected,
                    'kind': kind, 'target': target, 'value': value, 'actor': 'BO test reviewer', 'reason': 'Fixture evidence review',
                })
                if status == 201:
                    revision = response['revision']
                return status, response
            assert call('/api/autocab/review-schema')[0] == 200
            assert correct('FIELD_CONFIRM', 'switchover_tested', {'value': 'false', 'evidence_refs': ['fixture']})[0] == 400
            assert correct('TOPOLOGY_IMPORT', 'topology', {'version': 'bad'})[0] == 400
            assert call(cr)[1]['autocab']['review']['revision'] == 0
            # Simulate the source changing while remote validation is in flight.
            original_detail = server.detail
            original_validate = server.validate_review
            def change_during_validation(body):
                result = original_validate(body)
                def changed_detail(cr_id):
                    data = original_detail(cr_id)
                    data['snapshot']['snapshot_id'] = 'changed-source'
                    return data
                monkeypatch.setattr(server, 'detail', changed_detail)
                return result
            monkeypatch.setattr(server, 'validate_review', change_during_validation)
            assert correct('FIELD_CONFIRM', 'title', {'value': 'changed', 'evidence_refs': ['fixture']})[0] == 409
            monkeypatch.setattr(server, 'detail', original_detail)
            monkeypatch.setattr(server, 'validate_review', original_validate)
            assert call(cr)[1]['autocab']['review']['revision'] == 0
            for key, value in {'domain': 'IT_SYSTEMS', 'title': 'OCS RATING', 'rollback_duration_minutes': 11}.items():
                assert correct('FIELD_CONFIRM', key, {'value': value, 'evidence_refs': ['fixture:LLD']})[0] == 201
            assert correct('FIELD_CONFIRM', 'title', {'value': 'other', 'evidence_refs': ['fixture']}, expected=0)[0] == 409
            steps = snapshot['parsed']['scripts'][0]['steps']
            step = next(s for s in steps if s['phase'] == 'change')
            assert correct('STEP_CORRECT', step['uid'], {'node': 'OFFLINE-PE', 'ip': '192.0.2.1'})[0] == 201
            topology = {'version': 'fixture-v1', 'source': 'TEST ONLY LLD', 'assets': [
                {'id': 'pe', 'name': 'OFFLINE-PE', 'ip': '192.0.2.1', 'confirmed': True, 'evidence_refs': ['fixture:1']},
                {'id': 'service', 'name': 'TEST service', 'confirmed': True, 'evidence_refs': ['fixture:2']},
            ], 'dependencies': [{'provider': 'pe', 'consumer': 'service', 'confirmed': True, 'evidence_refs': ['fixture:3']}]}
            assert correct('TOPOLOGY_IMPORT', 'topology', topology)[0] == 201
            assert correct('EFFECT_CONFIRM', step['uid'], {'value': 'NODE_UNAVAILABLE', 'evidence_refs': ['fixture:action']})[0] == 201
            def evaluate():
                _, job = call(cr + '/autocab/jobs', {'source_revision': snapshot['source_revision']})
                deadline = time.monotonic() + 10
                while job['status'] in ('QUEUED', 'RUNNING') and time.monotonic() < deadline:
                    time.sleep(.05)
                    _, job = call(cr + '/autocab/jobs/' + job['job_id'])
                assert job['status'] == 'COMPLETE'
                assert not job.get('stale')
                return job['advisory']
            result = evaluate()
            assert result['review_revision'] == revision
            assert next(g for g in result['cab_evaluation']['groups'] if g['group'] == 'ROLLBACK')['status'] == 'FAIL'
            impact = next(i for i in result['impact_evaluation'] if i['step_uid'] == step['uid'])
            assert impact['paths'][0]['assets'] == ['pe', 'service']
            finding = next(f for f in result['findings'] if f['origin'] == 'AUTOCAB_LLM')
            assert correct('ANNOTATION_ACCEPT', finding['id'], None)[0] == 201
            assert call(cr)[1]['autocab']['latest']['stale']
            assert correct('ANNOTATION_REJECT', finding['id'], None)[0] == 201
            result = evaluate()
            _, exported = call(cr + '/autocab/review-export')
            assert exported['advisory']['review_revision'] == revision
            assert exported['review']['annotations'][finding['id']]['decision'] == 'REJECTED'
            assert exported['snapshot'] == snapshot
            assert exported['review']['events'][-1]['actor_type'] == 'LOCAL_SELF_DECLARED'
            topology['version'] = 'fixture-v2'
            assert correct('TOPOLOGY_IMPORT', 'topology', topology)[0] == 201
            assert call(cr)[1]['autocab']['latest']['stale']
            assert call(cr + '/autocab/review-export')[1]['advisory'] is None
            server.initialize()
            assert call(cr + '/autocab/review-export/' + exported['export_id'])[1] == exported
            assert call('/api/crs/CR-DEMO-001/autocab/review-export/' + exported['export_id'])[0] == 404
        finally:
            http.shutdown()
            http.server_close()
            thread.join(timeout=5)
