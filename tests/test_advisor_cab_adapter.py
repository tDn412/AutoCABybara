from app.advisor.cab_adapter import evaluate_confirmed_fields
from app.mop.ocs_evaluator import OCSCabEvaluator
from copy import deepcopy


def confirmed(value):
    return {'value': value, 'state': 'CONFIRMED', 'evidence_refs': ['review:1']}


def group(fields, name):
    return next(item for item in evaluate_confirmed_fields(fields)['groups'] if item['group'] == name)


def test_missing_is_not_false_and_confirmed_false_can_violate():
    fields = {key: confirmed(value) for key, value in {
        'is_active_standby_pair': True, 'simultaneous_active_standby': False,
        'target_nodes': ['A', 'B'],
    }.items()}
    assert group(fields, 'HA')['status'] == 'NOT_EVALUABLE'
    fields['switchover_tested'] = confirmed(False)
    assert group(fields, 'HA')['status'] == 'FAIL'
    fields['switchover_tested'] = confirmed(True)
    assert group(fields, 'HA')['status'] == 'PASS'


def test_partial_group_runs_without_defaults_for_unrelated_fields():
    fields = {key: confirmed(value) for key, value in {
        'domain': 'IT_SYSTEMS', 'title': 'OCS RATING', 'rollback_duration_minutes': 11,
    }.items()}
    assert group(fields, 'ROLLBACK')['status'] == 'FAIL'
    assert group(fields, 'DAYTIME')['status'] == 'NOT_EVALUABLE'


def test_unconfirmed_or_unproven_or_string_boolean_rejected():
    for bad in ({'value': False, 'state': 'CONFIRMED', 'evidence_refs': []}, confirmed('false')):
        result = evaluate_confirmed_fields({'switchover_tested': bad})
        assert 'switchover_tested' in result['field_errors']
    # judgement fields need a reviewer: an extracted value is rejected (inventory facts such as switchover_tested may be extracted)
    extracted = {'value': False, 'state': 'EXTRACTED', 'evidence_refs': ['file']}
    assert 'is_isolated_no_load' in evaluate_confirmed_fields({'is_isolated_no_load': extracted})['field_errors']


def test_timezone_required_and_inverted_sequence_fails():
    times = dict(zip(('t0_schedulable', 't1_execution_start', 't2_post_check_done', 't3_work_end'),
                     ('2026-09-25T01:00:00+07:00', '2026-09-25T02:00:00+07:00',
                      '2026-09-25T01:30:00+07:00', '2026-09-25T03:00:00+07:00')))
    assert group({'time_window': confirmed(times)}, 'TIME_SEQUENCE')['status'] == 'FAIL'
    times['t1_execution_start'] = '2026-09-25T02:00:00'
    assert group({'time_window': confirmed(times)}, 'TIME_SEQUENCE')['status'] == 'NOT_EVALUABLE'


def test_ocs_confirmed_checklist_rejects_coercion_defaults_and_naive_time():
    raw = OCSCabEvaluator.get_presets()['th1_pass'].model_dump(mode='json')
    assert group({'ocs_checklist': confirmed(raw)}, 'OCS_CHECKLIST')['status'] == 'PASS'
    for field, bad in [('affects_other_packages', 'false'),
                       ('rollback_duration_minutes', '8'),
                       ('rollback_duration_minutes', -1)]:
        changed = deepcopy(raw)
        changed['rating_checklist'][field] = bad
        assert group({'ocs_checklist': confirmed(changed)}, 'OCS_CHECKLIST')['status'] == 'NOT_EVALUABLE'
    missing = deepcopy(raw)
    del missing['rating_checklist']['rollback_duration_minutes']
    assert group({'ocs_checklist': confirmed(missing)}, 'OCS_CHECKLIST')['status'] == 'NOT_EVALUABLE'
    naive = deepcopy(raw)
    naive['time_window']['t0_schedulable'] = '2026-09-25T00:00:00'
    assert group({'ocs_checklist': confirmed(naive)}, 'OCS_CHECKLIST')['status'] == 'NOT_EVALUABLE'
    assert group({'ocs_checklist': confirmed(None)}, 'OCS_CHECKLIST')['status'] == 'NOT_APPLICABLE'


def gnoc_snapshot(**gnoc):
    return {'source_cr_id': 'CR_NORMAL_IP_1', 'cr': {'id': 'CR_NORMAL_IP_1', 'title': 'Khai báo định tuyến', 'scope': 'IP'},
            'parsed': {'gnoc': {'source_document': 'gnoc.docx', 'scope': 'IP', 'province': 'Hà Nội', **gnoc},
                       'scripts': [{'artifact_uid': 'mop', 'steps': [{'node': 'PDL-FW01', 'source': 'Execute!E5'}]}]}}


def test_source_facts_run_rules_without_reviewer():
    from app.compat.bo_canonical import source_fields
    fields = source_fields(gnoc_snapshot(start_at='23/07/2026 00:00:00', end_at='23/07/2026 04:30:00'))
    assert fields['domain'] == {'state': 'EXTRACTED', 'value': 'IP_BROADBAND', 'evidence_refs': ['GNOC:gnoc.docx:scope']}
    assert fields['time_window']['value'] == {'t1_execution_start': '2026-07-23T00:00:00+07:00', 't3_work_end': '2026-07-23T04:30:00+07:00'}
    result = evaluate_confirmed_fields(fields)
    status = {g['group']: g for g in result['groups']}
    assert not result['field_errors']
    # a night CR never needs "is the node isolated"; the passed rule records why
    assert status['DAYTIME']['status'] == 'PASS' and 'ngoài khung ban ngày' in status['DAYTIME']['passed_rules'][0]
    assert status['BILLING']['status'] == 'PASS' and status['BILLING']['auto_fields'] == ['time_window']
    assert 'GNOC:gnoc.docx:start_at' in status['BILLING']['evidence_refs']
    # no AGG/CT node: the region counts are not asked for
    assert status['CONCURRENCY']['status'] == 'NOT_APPLICABLE'
    # GNOC has no T0/T2: asked for precisely, not guessed
    assert status['TIME_SEQUENCE']['status'] == 'NOT_EVALUABLE'
    assert status['TIME_SEQUENCE']['missing_fields'] == ['time_window.t0_schedulable']
    assert status['HA']['questions'] == ['Có tác động vào cặp dự phòng Active/Standby?']


def test_source_facts_do_not_cover_judgement_fields_and_reviewer_wins():
    from app.compat.bo_canonical import source_fields
    fields = source_fields(gnoc_snapshot(start_at='23/07/2026 10:00:00', end_at='23/07/2026 12:00:00'))
    daytime = group(fields, 'DAYTIME')
    assert daytime['status'] == 'NOT_EVALUABLE' and daytime['missing_fields'] == ['is_isolated_no_load']
    fields['is_isolated_no_load'] = {'value': True, 'state': 'EXTRACTED', 'evidence_refs': ['gnoc']}
    assert 'is_isolated_no_load' in evaluate_confirmed_fields(fields)['field_errors']
    fields['is_isolated_no_load'] = confirmed(False)
    assert group(fields, 'DAYTIME')['status'] == 'FAIL'
    # a confirmed night start overrides the extracted daytime start
    fields['time_window'] = confirmed({'t1_execution_start': '2026-07-23T01:00:00+07:00'})
    assert group(fields, 'DAYTIME')['status'] == 'PASS'


def test_unknown_scope_or_unparsable_time_is_not_extracted():
    from app.compat.bo_canonical import source_fields
    snap = gnoc_snapshot(scope='Truyền dẫn', start_at='', end_at='sáng 23/7')
    snap['cr']['scope'] = 'Truyền dẫn'
    fields = source_fields(snap)
    assert 'domain' not in fields and 'time_window' not in fields
