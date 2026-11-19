"""Partial execution of existing CAB rules on confirmed or source-extracted inputs."""
from enum import Enum
from datetime import datetime
import json

from pydantic import BaseModel, TypeAdapter, ValidationError
from app.mop.ocs_models import OCSCabChecklistRequest

from app.rules.cab_deterministic_engine import DeterministicCABEngine
from app.rules.cab_models import CREvaluationRequest, CoreSafeguards, TimeWindow
from app.text import msg


# group -> (engine method, takes recommendations). Inputs are read lazily: a group only
# needs the fields its rules actually reach for this CR (e.g. a night CR never needs is_isolated_no_load).
GROUPS = {
    'TIME_SEQUENCE': ('_verify_time_sequence', False),
    'DAYTIME': ('_check_daytime_restrictions', True),
    'DOMAIN_WINDOW': ('_check_domain_time_windows', True),
    'BILLING': ('_check_billing_blackout_dates', True),
    'CONCURRENCY': ('_check_concurrency_and_blast_radius', False),
    'HA': ('_check_active_standby_rules', False),
    'PILOT': ('_check_first_node_and_scale', False),
    'ROLLBACK': ('_check_rollback_sla', False),
    'SAFEGUARDS': ('_check_core_safeguards', True),
    'OCS_CHECKLIST': ('_evaluate_ocs_checklist_6_1', True),
}
# Fields each group may read (shown in the review form); which ones are actually needed depends on the CR.
GROUP_INPUTS = {
    'TIME_SEQUENCE': ('time_window',),
    'DAYTIME': ('time_window', 'domain', 'target_nodes', 'title', 'is_isolated_no_load'),
    'DOMAIN_WINDOW': ('time_window', 'domain', 'risk_level', 'target_nodes', 'title', 'is_core_rehearsal'),
    'BILLING': ('time_window', 'domain', 'target_nodes', 'title', 'is_billing_cutover_service'),
    'CONCURRENCY': ('domain', 'target_nodes', 'target_region', 'concurrent_nodes_in_region', 'total_nodes_in_region'),
    'HA': ('is_active_standby_pair', 'simultaneous_active_standby', 'switchover_tested', 'target_nodes'),
    'PILOT': ('cr_id', 'domain', 'risk_level', 'is_first_node_or_pilot', 'has_lab_verification', 'affected_subscribers'),
    'ROLLBACK': ('domain', 'title', 'rollback_duration_minutes'),
    'SAFEGUARDS': ('core_safeguards',),
    'OCS_CHECKLIST': ('ocs_checklist',),
}
# Facts copied verbatim from the CR record / GNOC page / MOP may be used without a reviewer step.
# Judgement fields (pilot, HA pair, isolation, ...) always need CONFIRMED.
SOURCE_FIELDS = {'cr_id', 'title', 'domain', 'time_window', 'target_nodes', 'target_region',
                 # inventory facts from DCIM/NIMS (redundancy groups, node counts per region), each with DCIM evidence
                 'is_active_standby_pair', 'simultaneous_active_standby', 'concurrent_nodes_in_region', 'total_nodes_in_region',
                 'switchover_tested', 'is_billing_cutover_service', 'affected_subscribers',
                 # facts recorded on the GNOC CR form
                 'is_first_node_or_pilot', 'has_lab_verification', 'core_safeguards'}
# What to ask the BO when a rule needs a field nobody has provided.
QUESTIONS = {
    'cr_id': msg('advisor.cab_adapter.question_cr_id'), 'title': msg('advisor.cab_adapter.question_title'), 'domain': msg('advisor.cab_adapter.question_domain'),
    'target_nodes': msg('advisor.cab_adapter.question_target_nodes'), 'target_region': msg('advisor.cab_adapter.question_target_region'),
    'risk_level': msg('advisor.cab_adapter.question_risk_level'),
    'time_window': msg('advisor.cab_adapter.question_time_window'),
    'time_window.t0_schedulable': msg('advisor.cab_adapter.question_time_window_t0_schedulable'),
    'time_window.t1_execution_start': msg('advisor.cab_adapter.question_time_window_t1_execution_start'),
    'time_window.t2_post_check_done': msg('advisor.cab_adapter.question_time_window_t2_post_check_done'),
    'time_window.t3_work_end': msg('advisor.cab_adapter.question_time_window_t3_work_end'),
    'is_isolated_no_load': msg('advisor.cab_adapter.question_is_isolated_no_load'),
    'is_core_rehearsal': msg('advisor.cab_adapter.question_is_core_rehearsal'),
    'is_billing_cutover_service': msg('advisor.cab_adapter.question_is_billing_cutover_service'),
    'concurrent_nodes_in_region': msg('advisor.cab_adapter.question_concurrent_nodes_in_region'),
    'total_nodes_in_region': msg('advisor.cab_adapter.question_total_nodes_in_region'),
    'is_active_standby_pair': msg('advisor.cab_adapter.question_is_active_standby_pair'),
    'simultaneous_active_standby': msg('advisor.cab_adapter.question_simultaneous_active_standby'),
    'switchover_tested': msg('advisor.cab_adapter.question_switchover_tested'),
    'is_first_node_or_pilot': msg('advisor.cab_adapter.question_is_first_node_or_pilot'),
    'has_lab_verification': msg('advisor.cab_adapter.question_has_lab_verification'),
    'affected_subscribers': msg('advisor.cab_adapter.question_affected_subscribers'),
    'rollback_duration_minutes': msg('advisor.cab_adapter.question_rollback_duration_minutes'),
    'core_safeguards': msg('advisor.cab_adapter.question_core_safeguards'),
    'ocs_checklist': msg('advisor.cab_adapter.question_ocs_checklist'),
}


class _Missing(Exception):
    def __init__(self, field):
        super().__init__(field)
        self.field = field


class _Inputs:
    """Attribute view over the known values; reading an unknown one stops the group as NOT_EVALUABLE."""
    def __init__(self, values, prefix=''):
        self._values, self._prefix, self._read = values, prefix, set()

    def __getattr__(self, name):
        if name.startswith('_'):
            raise AttributeError(name)
        if name not in self._values:
            raise _Missing(self._prefix + name)
        self._read.add(name)
        return self._values[name]


def require_explicit_nested(value):
    if isinstance(value, BaseModel):
        if value.model_fields_set != set(type(value).model_fields):
            raise ValueError('Nested default values are not evidence')
        for name in type(value).model_fields:
            require_explicit_nested(getattr(value, name))
    elif isinstance(value, list):
        for item in value:
            require_explicit_nested(item)
    elif isinstance(value, datetime) and value.utcoffset() is None:
        raise ValueError('Timezone required')


def confirmed_values(fields):
    values, errors = {}, {}
    for name, record in fields.items():
        if name not in CREvaluationRequest.model_fields:
            errors[name] = 'UNKNOWN_FIELD'
            continue
        allowed = {'CONFIRMED', 'EXTRACTED'} if name in SOURCE_FIELDS else {'CONFIRMED'}
        if (not isinstance(record, dict) or record.get('state') not in allowed
            or not isinstance(record.get('evidence_refs'), list) or not record['evidence_refs']
            or any(not isinstance(ref, str) or not ref.strip() for ref in record['evidence_refs'])):
            errors[name] = 'CONFIRMATION_AND_EVIDENCE_REQUIRED'
            continue
        raw = record.get('value')
        try:
            if name == 'ocs_checklist':
                # JSON strict mode accepts ISO dates and enum strings, but never
                # turns a textual boolean or a numeric string into confirmed data.
                value = None if raw is None else OCSCabChecklistRequest.model_validate_json(json.dumps(raw), strict=True)
                require_explicit_nested(value)
                if value and value.rating_checklist and value.rating_checklist.rollback_duration_minutes < 0:
                    raise ValueError('Negative rollback duration')
            elif name == 'time_window':
                # GNOC gives only T1/T3; the absent marks are asked for when a rule reaches them.
                if not isinstance(raw, dict) or not raw or set(raw) - set(TimeWindow.model_fields):
                    raise ValueError('Unknown or empty time marks')
                marks = {key: TypeAdapter(datetime).validate_python(text) for key, text in raw.items()}
                if any(mark.utcoffset() is None for mark in marks.values()):
                    raise ValueError('Timezone required')
                value = marks
            elif name == 'core_safeguards':
                if not isinstance(raw, dict) or set(raw) != set(CoreSafeguards.model_fields):
                    raise ValueError('Every nested field must be explicit')
                for key, field in CoreSafeguards.model_fields.items():
                    TypeAdapter(field.annotation).validate_python(raw[key], strict=True)
                value = CoreSafeguards.model_validate(raw)
            else:
                annotation = CREvaluationRequest.model_fields[name].annotation
                value = annotation(raw) if isinstance(annotation, type) and issubclass(annotation, Enum) else TypeAdapter(annotation).validate_python(raw, strict=True)
            if name in ('affected_subscribers', 'concurrent_nodes_in_region', 'rollback_duration_minutes') and value < 0:
                raise ValueError('Negative count')
            if name == 'total_nodes_in_region' and value <= 0:
                raise ValueError('Positive denominator required')
            values[name] = value
        except (ValidationError, ValueError, TypeError):
            errors[name] = 'INVALID_VALUE'
    return values, errors


def evaluate_confirmed_fields(fields):
    values, errors = confirmed_values(fields)
    results = []
    for group, (method, recommendations) in GROUPS.items():
        result = {'group': group, 'status': 'NOT_EVALUABLE', 'missing_fields': [], 'questions': [],
                  'violations': [], 'passed_rules': [], 'recommendations': [], 'evidence_refs': [], 'auto_fields': []}
        if group == 'OCS_CHECKLIST' and 'domain' in values and values['domain'].value != 'IT_SYSTEMS' and 'ocs_checklist' not in values:
            result.update(status='NOT_APPLICABLE', evidence_refs=fields['domain']['evidence_refs'])
            results.append(result)
            continue
        inputs = _Inputs({**values, 'time_window': _Inputs(values['time_window'], 'time_window.')} if 'time_window' in values else values)
        violations, passed, recs = [], [], []
        missing = None
        try:
            if group == 'TIME_SEQUENCE':
                target = inputs.time_window
            else:
                target = inputs
            getattr(DeterministicCABEngine, method)(*([target, violations, passed] + ([recs] if recommendations else [])))
        except _Missing as gap:
            missing = gap.field
        read = sorted(inputs._read)
        result.update(evidence_refs=[ref for name in read for ref in fields[name]['evidence_refs']],
                      auto_fields=[name for name in read if fields[name]['state'] == 'EXTRACTED'],
                      violations=[item.model_dump(mode='json') for item in violations],
                      passed_rules=passed, recommendations=recs)
        if violations:
            result['status'] = 'FAIL'
        elif missing is None:
            result['status'] = 'PASS' if passed else 'NOT_APPLICABLE'
        if missing is not None:
            result.update(missing_fields=[missing], questions=[QUESTIONS.get(missing, missing)])
        results.append(result)
    return {'rule_version': 'existing-cab-engine/lazy-v2', 'groups': results, 'field_errors': errors}
