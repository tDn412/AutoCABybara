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
    for bad in ({'value': False, 'state': 'EXTRACTED', 'evidence_refs': ['file']},
                {'value': False, 'state': 'CONFIRMED', 'evidence_refs': []},
                confirmed('false')):
        result = evaluate_confirmed_fields({'switchover_tested': bad})
        assert 'switchover_tested' in result['field_errors']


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
