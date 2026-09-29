import base64
import copy
import json
import sys
import tempfile
import threading
import unittest
from unittest.mock import patch
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from openpyxl import Workbook

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import server
from parser import classify, classify_action, classify_task, classify_without_action, is_write_block_end, is_write_block_start, parse_mop
from providers import simulate
from canonical import build_snapshot, review_suggestions

ROOT = Path(__file__).resolve().parents[2]


class ParserTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.mytel = parse_mop(next(ROOT.glob('*MYTEL.xlsx')))
        cls.vipa = parse_mop(ROOT / 'Kich ban vipa.xlsx')

    def test_node_groups_expanded_without_losing_devices(self):
        self.assertEqual(len(self.mytel['nodes']), 10)
        group = [s for s in self.mytel['steps'] if s['source'] == 'Check Before Change!E10']
        self.assertEqual(len(group), 6)
        self.assertEqual(len({s['node'] for s in group}), 6)

    def test_steps_and_tasks_have_artifact_scoped_stable_uids(self):
        self.assertTrue(self.mytel['artifact_uid'].startswith('artifact-'))
        step_uids = [step['uid'] for step in self.mytel['steps']]
        self.assertEqual(len(step_uids), len(set(step_uids)))
        self.assertTrue(all(step['artifact_uid'] == self.mytel['artifact_uid'] for step in self.mytel['steps']))
        self.assertTrue(all(task['uid'].startswith('task-') for task in self.mytel['tasks']))

    def test_same_file_in_two_cr_occurrences_has_distinct_uids(self):
        path = next(ROOT.glob('*MYTEL.xlsx'))
        first = parse_mop(path, occurrence_namespace='CR_ONE')
        second = parse_mop(path, occurrence_namespace='CR_TWO')
        self.assertNotEqual(first['artifact_uid'], second['artifact_uid'])
        self.assertTrue(set(step['uid'] for step in first['steps']).isdisjoint(
            step['uid'] for step in second['steps']))

    def test_review_suggestions_are_source_backed_but_not_confirmed(self):
        snapshot = build_snapshot({'id': 'CR-1', 'title': 'Thử nghiệm', 'origin': 'LOCAL'}, [self.mytel])
        suggestions = review_suggestions(snapshot)
        self.assertEqual(suggestions['cr_id']['value'], 'CR-1')
        self.assertEqual(suggestions['title']['state'], 'EXTRACTED')
        suggested_nodes = suggestions['target_nodes']['value']
        self.assertEqual(set(suggested_nodes), {node['name'] for node in self.mytel['nodes']})
        self.assertEqual(len(suggested_nodes), len(set(suggested_nodes)))
        self.assertTrue(all(suggestions[key]['evidence_refs'] for key in suggestions))
        self.assertNotIn('CONFIRMED', {item['state'] for item in suggestions.values()})

    def test_sequence_fallback_is_tracked_per_node(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'per-node-sequence.xlsx'
            book = Workbook()
            before = book.active
            before.title = 'Check Before Change'
            execute = book.create_sheet('Execute')
            book.create_sheet('Check After Change')
            execute['B4'] = 'NODE-A - 10.0.0.1'
            execute['E4'] = 'configure terminal'
            execute['F4'] = 'Không lỗi'
            execute['B5'] = 'NODE-A - 10.0.0.1\nNODE-B - 10.0.0.2'
            execute['E5'] = 'show running-config'
            execute['F5'] = 'Có cấu hình'
            book.save(path)
            parsed = parse_mop(path)
            shared = {step['node']: step for step in parsed['steps'] if step['source'] == 'Execute!E5'}
            self.assertEqual(shared['NODE-A']['phase'], 'after')
            self.assertEqual(shared['NODE-B']['phase'], 'before')

    def test_vipa_generated_rows_are_audited_when_excluded(self):
        self.assertIn('ignored_rows', self.vipa)
        self.assertTrue(all(row['reason'] == 'VIPA_GENERATED_GATEPRO_STEP' for row in self.vipa['ignored_rows']))

    def test_known_next_hop_mismatch_and_scope(self):
        findings = [f for f in self.mytel['findings'] if f['code'] == 'NEXT_HOP_MISMATCH']
        self.assertEqual(len(findings), 1)
        self.assertEqual(findings[0]['source'], 'Execute!E83')
        self.assertIn('10.240.242.6', findings[0]['detail'])
        self.assertIn('10.240.242.2', findings[0]['detail'])
        self.assertEqual(findings[0]['node'], 'PDL9103DCS02')

    def test_vipa_findings(self):
        codes = [f['code'] for f in self.vipa['findings']]
        self.assertEqual(codes.count('WRITE_IN_CHECK'), 4)
        self.assertEqual(codes.count('UNRESOLVED_PARAMETER'), 4)
        self.assertIn('AMBIGUOUS_EXPECTED', codes)
        self.assertEqual(len(self.vipa['nodes']), 2)

    def test_rollback_keeps_own_command_sequence(self):
        rows = [s for s in self.mytel['steps'] if s['node'] == 'PDL9103DCS02' and s['phase'] == 'rollback']
        self.assertEqual(rows[0]['command'], 'configure terminal')
        self.assertTrue(any('Vlan910 10.240.242.14' in s['command'] for s in rows))
        self.assertEqual(rows[-1]['command'], 'copy running-config startup-config')

    def test_canonical_steps_follow_mop_workflow_order(self):
        """Parser output is a CAB runbook: rollback comes only after normal flow."""
        orders = [step['execution_order'] for step in self.mytel['steps']]
        self.assertEqual(orders, sorted(orders))
        rollback_orders = [step['execution_order'] for step in self.mytel['steps'] if step['source_phase'] == 'rollback']
        normal_orders = [step['execution_order'] for step in self.mytel['steps'] if step['source_phase'] != 'rollback']
        self.assertGreater(min(rollback_orders), max(normal_orders))

    def test_merged_node_is_retained_through_execute_block(self):
        path = ROOT / 'CR_NORMAL_IP_20025404408' / '143327485_VNM.BO.INTRANET_CLOUD.SW_FW.CIS_FTG.Moving gateway IDC.xlsx'
        parsed = parse_mop(path)
        block = [step for step in parsed['steps'] if step['source'].startswith('Execute!E') and 115 <= step['row'] <= 130]
        self.assertTrue(block)
        self.assertTrue(all(step['node'] == 'HLC9106SVI03' for step in block))

    def test_block_and_unknown_do_not_become_pass(self):
        r = simulate(self.vipa, 'normal')
        self.assertEqual(r['counts']['BLOCKED'], 2)
        # Legacy rows without the newly mandatory action prefix remain visible
        # as UNKNOWN and must never be turned into PASS by the mock runner.
        self.assertGreaterEqual(r['counts']['UNKNOWN'], 4)
        self.assertTrue(all(s['status']=='BLOCKED' for s in r['results'] if s['command'].startswith('copy ')))
        self.assertTrue(all(not s['output'] for s in r['results'] if s['status']=='BLOCKED'))

    def test_scenario_warning_and_timeout(self):
        good, bad, offline = [simulate(self.mytel, mode) for mode in ('normal','warning','offline')]
        self.assertEqual(good['counts']['FAIL'], 0)
        self.assertGreater(bad['counts']['FAIL'], 0)
        self.assertEqual(bad['metrics'][0]['cpu'], 92)
        self.assertEqual(offline['counts']['PASS'], 0)
        self.assertGreater(offline['counts']['ERROR'], 0)
        self.assertTrue(all(m['cpu'] is None for m in offline['metrics']))

    def test_vipa_and_ipms_share_the_same_mock_metrics(self):
        result = simulate(self.mytel, 'warning')
        metrics = {item['name']: item for item in result['metrics']}
        resource_rows = [row for row in result['results'] if row['output'] and 'CPU usage:' in row['output']]
        self.assertTrue(resource_rows)
        for row in resource_rows:
            self.assertIn(f"CPU usage: {metrics[row['node']]['cpu']}%", row['output'])
            self.assertIn(f"Memory usage: {metrics[row['node']]['memory']}%", row['output'])

    def test_unsupported_command_never_receives_mock_output(self):
        mop = copy.deepcopy(self.vipa)
        step = next(s for s in mop['steps'] if s['kind'] == 'READ_CANDIDATE')
        step['command']='show arbitrary command';step['expected']='NOT NULL'
        row = next(r for r in simulate(mop,'normal')['results'] if r['step_id']==step['id'])
        self.assertEqual(row['status'], 'UNKNOWN')
        self.assertEqual(row['output'], '')
        self.assertEqual(classify('copy running-config startup-config'), 'WRITE')

    def test_vendor_configuration_prefixes_are_always_write_candidates(self):
        examples = {
            'Cisco': 'interface Ethernet1/1',
            'Juniper': 'commit confirmed 5',
            'Huawei': 'system-view',
            'Nokia': 'service vprn 100 customer 1 create',
            'Arista': 'switchport trunk allowed vlan add 200',
            'F5': 'tmsh modify ltm virtual app-vs destination 10.0.0.1:443',
            'A10': 'slb server app-01 10.0.0.1',
            'Check Point': 'mgmt_cli install-policy policy-package Standard',
            'HPE': 'undo ip route-static 10.0.0.0 24',
            'Fortinet': 'set allowaccess ping https ssh',
        }
        for vendor, command in examples.items():
            with self.subTest(vendor=vendor):
                self.assertEqual(classify(command), 'WRITE')
        # CAB treats command-context delimiters and commit as Execute actions.
        for command in ('return', 'exit', 'end', 'commit confirmed 5'):
            self.assertEqual(classify(command), 'WRITE')
        self.assertEqual(classify('ping 10.60.249.201'), 'READ_CANDIDATE')

    def test_fortios_context_navigation_does_not_end_precheck_window(self):
        from parser import is_context_navigation, is_effective_change
        for command in ('end', 'config vdom', 'edit A'):
            with self.subTest(command=command):
                self.assertTrue(is_context_navigation(command, 'NO CHECK'))
                self.assertFalse(is_effective_change(command, 'NO CHECK'))
        self.assertTrue(is_effective_change('config router static', 'IS NULL'))
        phase = classify_without_action('get router info routing-table all', 'change', False)
        self.assertEqual(phase[:3], ('before', 'PRECHECK', 'RULE_SEQUENCE'))

    def test_bounded_vendor_configuration_block_promotes_manual_subcommands(self):
        for command in ('configure terminal', 'configure private', 'system-view', 'config vdom'):
            self.assertTrue(is_write_block_start(command), command)
        for command in ('end', 'commit', 'exit', 'return', 'publish'):
            self.assertTrue(is_write_block_end(command), command)
        self.assertEqual(
            classify_without_action('route-target import 65101:2910000', 'change', False, True)[:3],
            ('change', 'CHANGE', 'RULE_WRITE_BLOCK'),
        )
        # A read command stays governed by the established sequence rule.
        self.assertEqual(
            classify_without_action('show vrf', 'change', False, True)[:3],
            ('before', 'PRECHECK', 'RULE_SEQUENCE'),
        )

    def test_action_prefix_is_authoritative_and_unrecognized_text_is_unknown(self):
        self.assertEqual(classify_action('Precheck kiểm tra uplink', 'change')[:3],
                         ('before', 'PRECHECK', 'STANDARD_PREFIX'))
        self.assertEqual(classify_action('Aftercheck kiểm tra route', 'after')[:3],
                         ('after', 'AFTERCHECK', 'STANDARD_PREFIX'))
        self.assertEqual(classify_action('1. Khai báo static route', 'change')[:3],
                         ('change', 'CHANGE', 'STANDARD_PREFIX'))
        self.assertEqual(classify_action('Thay đổi route tĩnh', 'change')[:3],
                         ('change', 'CHANGE', 'STANDARD_PREFIX'))
        self.assertEqual(classify_action('Bỏ khai báo static route', 'rollback')[:3],
                         ('unknown', 'UNCLASSIFIED', 'UNRECOGNIZED_DESCRIPTION'))
        self.assertEqual(classify_action('Kiểm tra route', 'change')[:3],
                         ('unknown', 'UNCLASSIFIED', 'UNRECOGNIZED_DESCRIPTION'))

    def test_missing_action_uses_deterministic_sequence_rule(self):
        self.assertEqual(classify_without_action('show ip route 10.136.0.0/16', 'change', False)[:3],
                         ('before', 'PRECHECK', 'RULE_SEQUENCE'))
        self.assertEqual(classify_without_action('configure terminal', 'change', False)[:3],
                         ('change', 'CHANGE', 'RULE_COMMAND_WRITE'))
        self.assertEqual(classify_without_action('show ip route 10.136.0.0/16', 'change', True)[:3],
                         ('after', 'AFTERCHECK', 'RULE_SEQUENCE'))
        self.assertEqual(classify_without_action('no ip route 10.136.0.0/16', 'rollback', True)[:3],
                         ('rollback', 'ROLLBACK', 'RULE_ROLLBACK_COLUMN'))

    def test_sheet_and_task_rules_are_applied_before_command_fallback(self):
        before = [s for s in self.vipa['steps'] if s['source'].startswith('Check Before Change!')]
        after = [s for s in self.vipa['steps'] if s['source'].startswith('Check After Change!')]
        self.assertTrue(before)
        self.assertTrue(after)
        self.assertTrue(all(s['phase'] == 'before' and s['classification_evidence'] == 'RULE_SHEET' for s in before))
        self.assertTrue(all(s['phase'] == 'after' and s['classification_evidence'] == 'RULE_SHEET' for s in after))
        self.assertEqual(classify_task('Kiểm tra route global not-exist', False)[:3],
                         ('before', 'PRECHECK', 'RULE_TASK'))
        self.assertEqual(classify_task('Kiểm tra route global exist', True)[:3],
                         ('after', 'AFTERCHECK', 'RULE_TASK'))
        self.assertEqual(classify_task('Khai báo static route', False)[:3],
                         ('change', 'CHANGE', 'RULE_TASK'))
        self.assertFalse(any('Mở GatePro Client' in s['command'] for s in self.vipa['steps']
                             if s['source'].startswith('Execute!')))

    def test_action_description_wins_over_sequence_fallback(self):
        # A declared Precheck remains a precheck even after a prior write.
        self.assertEqual(classify_action('Precheck xác nhận route', 'change')[:3],
                         ('before', 'PRECHECK', 'STANDARD_PREFIX'))

    def test_nonstandard_description_continues_to_deterministic_fallback(self):
        """A filled but unrecognized Execute description must not stop the rule chain."""
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'fallback-description.xlsx'
            book = Workbook()
            before = book.active
            before.title = 'Check Before Change'
            execute = book.create_sheet('Execute')
            after = book.create_sheet('Check After Change')
            execute['B4'] = 'NODE-01 - 10.0.0.1'
            execute['D4'] = 'Diễn giải tự do chưa chuẩn hoá'
            execute['E4'] = 'configure terminal'
            execute['F4'] = 'Không lỗi'
            book.save(path)

            parsed = parse_mop(path)
            step = next(item for item in parsed['steps'] if item['source'] == 'Execute!E4')
            self.assertEqual(step['phase'], 'change')
            self.assertEqual(step['action_class'], 'CHANGE')
            self.assertEqual(step['classification_evidence'], 'RULE_COMMAND_WRITE')


class ApiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        server.DATA = Path(cls.tmp.name)
        server.initialize()
        cls.http = server.ThreadingHTTPServer(('127.0.0.1',0), server.Handler)
        cls.thread = threading.Thread(target=cls.http.serve_forever, daemon=True)
        cls.thread.start()
        cls.base = f'http://127.0.0.1:{cls.http.server_port}'

    @classmethod
    def tearDownClass(cls):
        cls.http.shutdown();cls.http.server_close();cls.thread.join();cls.tmp.cleanup()

    def request(self,path,data=None,headers=None):
        h = {'Content-Type':'application/json','X-CAB-Demo':'1'}
        h.update(headers or {})
        req = Request(self.base+path, data=json.dumps(data).encode() if data is not None else None,headers=h)
        try:
            with urlopen(req,timeout=10) as r:return r.status,r.read()
        except HTTPError as r:
            return r.code,r.read()

    def test_load_local_files_and_unconfirmed_guide(self):
        status, raw = self.request('/api/crs/CR-DEMO-001')
        self.assertEqual(status,200)
        d=json.loads(raw)
        self.assertNotIn('path',d['cr'])
        self.assertEqual(d['guides'][0]['association'],'UNCONFIRMED')
        self.assertIn('CONFIG TENANT','\n'.join(f['value'] for f in d['guides'][0]['guide_fields']))

    def test_initialize_refreshes_demo_paths_after_workspace_move(self):
        with server.connect() as db:
            db.execute("UPDATE cr SET path=? WHERE id='CR-DEMO-001'", (r'C:\\old-workspace\\mop.xlsx',))
        server.initialize()
        with server.connect() as db:
            row = db.execute("SELECT path FROM cr WHERE id='CR-DEMO-001'").fetchone()
        self.assertTrue(Path(row['path']).is_file())
        self.assertTrue(str(row['path']).startswith(str(ROOT)))

    def test_simulate_review_history_export(self):
        d=json.loads(self.request('/api/crs/CR-DEMO-002')[1])
        status,body=self.request('/api/crs/CR-DEMO-002/simulate',{'scenario':'offline','file_hash':d['mop']['hash']})
        self.assertEqual(status,200)
        run_id=json.loads(body)['id']
        status,_=self.request('/api/crs/CR-DEMO-002/review',{'file_hash':d['mop']['hash'],'run_id':run_id,'decision':'NEEDS_UPDATE','note':'Bổ sung tham số và bỏ lệnh ghi trong check.'})
        self.assertEqual(status,200)
        d=json.loads(self.request('/api/crs/CR-DEMO-002')[1])
        self.assertEqual(d['latest']['id'],run_id)
        self.assertEqual(d['reviews'][0]['run_id'],run_id)
        status,body=self.request('/api/crs/CR-DEMO-002/report')
        self.assertEqual(status,200)
        self.assertIn('KHÔNG PHẢI PHÊ DUYỆT CAB',body.decode())

    def test_stale_hash_rejected(self):
        status,_=self.request('/api/crs/CR-DEMO-001/simulate',{'scenario':'normal','file_hash':'old'})
        self.assertEqual(status,409)

    def test_autocab_advisory_is_bound_to_source_revision(self):
        detail = json.loads(self.request('/api/crs/CR-DEMO-001')[1])
        snapshot = detail['snapshot']
        result = {
            'advisory_id': 'advisory-test-001', 'snapshot_id': snapshot['snapshot_id'],
            'source_cr_id': 'CR-DEMO-001', 'source_revision': snapshot['source_revision'],
            'parse_id': snapshot['parse_id'], 'review_revision': 0, 'status': 'PARTIAL',
            'created_at': '2026-09-24T00:00:00+00:00', 'result_hash': 'result-hash',
            'message': 'Kết quả hỗ trợ', 'stages': [], 'findings': [],
        }
        with patch.object(server, 'evaluate_with_autocab', return_value=result):
            status, _ = self.request('/api/crs/CR-DEMO-001/autocab', {'source_revision': snapshot['source_revision']})
        self.assertEqual(status, 201)
        refreshed = json.loads(self.request('/api/crs/CR-DEMO-001')[1])
        self.assertEqual(refreshed['autocab']['latest']['advisory_id'], 'advisory-test-001')
        self.assertFalse(refreshed['autocab']['latest']['stale'])
        status, exported = self.request('/api/crs/CR-DEMO-001/autocab/export')
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(exported)['advisory_id'], 'advisory-test-001')
        with patch.object(server, 'evaluate_with_autocab', return_value=result):
            status, _ = self.request('/api/crs/CR-DEMO-001/autocab', {'source_revision': 'old'})
        self.assertEqual(status, 409)

    def test_snapshot_is_persisted_and_reused(self):
        first = json.loads(self.request('/api/crs/CR-DEMO-001')[1])['snapshot']
        second = json.loads(self.request('/api/crs/CR-DEMO-001')[1])['snapshot']
        self.assertEqual(first, second)
        with server.connect() as db:
            row = db.execute('SELECT parse_id,payload FROM cab_source_snapshot WHERE snapshot_id=?',
                             (first['snapshot_id'],)).fetchone()
        self.assertEqual(row['parse_id'], first['parse_id'])
        self.assertEqual(json.loads(row['payload'])['source_revision'], first['source_revision'])

    def test_autocab_background_job_is_owned_by_cr_and_persists_result(self):
        snapshot = json.loads(self.request('/api/crs/CR-DEMO-001')[1])['snapshot']
        queued = {
            'job_id': 'job-11111111-1111-1111-1111-111111111111',
            'snapshot_id': snapshot['snapshot_id'], 'status': 'QUEUED', 'attempts': 0,
            'advisory_id': None, 'error_code': None,
            'created_at': '2026-09-25T00:00:00+00:00', 'updated_at': '2026-09-25T00:00:00+00:00',
            'advisory': None,
        }
        result = {
            'advisory_id': 'advisory-background-001', 'snapshot_id': snapshot['snapshot_id'],
            'source_cr_id': 'CR-DEMO-001', 'source_revision': snapshot['source_revision'],
            'parse_id': snapshot['parse_id'], 'review_revision': 0, 'status': 'PARTIAL',
            'created_at': '2026-09-25T00:00:01+00:00', 'result_hash': 'background-result',
            'message': 'Kết quả hỗ trợ', 'stages': [], 'findings': [],
        }
        with patch.object(server, 'enqueue_autocab', return_value=queued):
            status, body = self.request('/api/crs/CR-DEMO-001/autocab/jobs',
                                        {'source_revision': snapshot['source_revision']})
        self.assertEqual(status, 202)
        complete = dict(queued, status='COMPLETE', advisory_id=result['advisory_id'], advisory=result)
        with patch.object(server, 'get_autocab_job', return_value=complete):
            status, body = self.request('/api/crs/CR-DEMO-001/autocab/jobs/' + queued['job_id'])
        self.assertEqual(status, 200)
        self.assertFalse(json.loads(body)['stale'])
        refreshed = json.loads(self.request('/api/crs/CR-DEMO-001')[1])
        self.assertEqual(refreshed['autocab']['latest']['advisory_id'], result['advisory_id'])

    def test_invalid_files_and_path_names_rejected(self):
        for filename,content in [('invalid.xlsx',b'bad file'),('../escape.xlsx',b'bad file')]:
            status,_=self.request('/api/import',{'title':'Test','filename':filename,'content':base64.b64encode(content).decode()})
            self.assertEqual(status,400)

    def test_upload_real_mop(self):
        content=(ROOT/'Kich ban vipa.xlsx').read_bytes()
        status,body=self.request('/api/import',{'title':'MOP thử import','filename':'test.xlsx','content':base64.b64encode(content).decode()})
        self.assertEqual(status,201)
        new_id=json.loads(body)['id']
        d=json.loads(self.request('/api/crs/'+new_id)[1])
        self.assertEqual(d['cr']['origin'],'LOCAL_UPLOAD')
        self.assertEqual(d['mop']['filename'],'test.xlsx')

    def test_cross_origin_writes_rejected(self):
        status,_=self.request('/api/import',{}, {'Origin':'https://example.com'})
        self.assertEqual(status,403)

    def test_real_cr_ids_sync_download_and_simulation(self):
        status,body=self.request('/api/sync',{})
        self.assertEqual(status,200)
        results=json.loads(body)['results']
        self.assertTrue(any(result['id']=='CR_NORMAL_IP_20025594869' for result in results))
        self.assertTrue(any(result['id']=='CR_NORMAL_IP_20025640213' for result in results))
        cr='CR_NORMAL_IP_20025640213'
        status,body=self.request('/api/crs/'+cr)
        self.assertEqual(status,200)
        d=json.loads(body)
        self.assertEqual(d['cr']['status'],'Đóng')
        status,body=self.request(d['attachments'][0]['url'])
        self.assertEqual(status,200)
        self.assertTrue(body.startswith(b'PK'))
        status,_=self.request('/api/crs/'+cr+'/simulate',{'file_hash':d['mop']['hash'],'scenario':'normal'})
        self.assertEqual(status,200)


if __name__ == '__main__':
    unittest.main()
