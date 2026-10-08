"""Partial execution of existing CAB rules using confirmed inputs only."""
from types import SimpleNamespace
from enum import Enum
from datetime import datetime
import json

from pydantic import BaseModel, TypeAdapter, ValidationError
from app.mop.ocs_models import OCSCabChecklistRequest

from app.rules.cab_deterministic_engine import DeterministicCABEngine
from app.rules.cab_models import CREvaluationRequest, CoreSafeguards, TimeWindow


# These prerequisites cover every attribute read by each existing engine method.
GROUPS = {
    'TIME_SEQUENCE': ('_verify_time_sequence', ('time_window',), False),
    'DAYTIME': ('_check_daytime_restrictions', ('time_window', 'domain', 'target_nodes', 'title', 'is_isolated_no_load'), True),
    'DOMAIN_WINDOW': ('_check_domain_time_windows', ('time_window', 'domain', 'risk_level', 'target_nodes', 'title', 'is_core_rehearsal'), True),
    'BILLING': ('_check_billing_blackout_dates', ('time_window', 'domain', 'target_nodes', 'title', 'is_billing_cutover_service'), True),
    'CONCURRENCY': ('_check_concurrency_and_blast_radius', ('domain', 'target_nodes', 'target_region', 'concurrent_nodes_in_region', 'total_nodes_in_region'), False),
    'HA': ('_check_active_standby_rules', ('is_active_standby_pair', 'simultaneous_active_standby', 'switchover_tested', 'target_nodes'), False),
    'PILOT': ('_check_first_node_and_scale', ('cr_id', 'domain', 'risk_level', 'is_first_node_or_pilot', 'has_lab_verification', 'affected_subscribers'), False),
    'ROLLBACK': ('_check_rollback_sla', ('domain', 'title', 'rollback_duration_minutes'), False),
    'SAFEGUARDS': ('_check_core_safeguards', ('core_safeguards',), True),
    'OCS_CHECKLIST': ('_evaluate_ocs_checklist_6_1', ('ocs_checklist',), True),
}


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
        if (not isinstance(record, dict) or record.get('state') != 'CONFIRMED'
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
            elif name in ('time_window', 'core_safeguards'):
                model = TimeWindow if name == 'time_window' else CoreSafeguards
                if not isinstance(raw, dict) or set(raw) != set(model.model_fields):
                    raise ValueError('Every nested field must be explicit')
                if name == 'core_safeguards':
                    for key, field in model.model_fields.items():
                        TypeAdapter(field.annotation).validate_python(raw[key], strict=True)
                value = model.model_validate(raw)
                if name == 'time_window' and any(getattr(value, key).utcoffset() is None for key in model.model_fields):
                    raise ValueError('Timezone required')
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
    for group, (method, required, recommendations) in GROUPS.items():
        missing = [name for name in required if name not in values]
        result = {'group': group, 'status': 'NOT_EVALUABLE', 'missing_fields': missing,
                  'violations': [], 'passed_rules': [], 'recommendations': [],
                  'evidence_refs': [ref for name in required if name in values for ref in fields[name]['evidence_refs']]}
        if group == 'OCS_CHECKLIST' and 'domain' in values and values['domain'].value != 'IT_SYSTEMS' and 'ocs_checklist' not in values:
            result.update(status='NOT_APPLICABLE', missing_fields=[], evidence_refs=fields['domain']['evidence_refs'])
            results.append(result)
            continue
        if not missing:
            violations, passed, recs = [], [], []
            target = values['time_window'] if group == 'TIME_SEQUENCE' else SimpleNamespace(**values)
            args = [target, violations, passed] + ([recs] if recommendations else [])
            getattr(DeterministicCABEngine, method)(*args)
            result.update(status='FAIL' if violations else 'PASS' if passed else 'NOT_APPLICABLE',
                          violations=[item.model_dump(mode='json') for item in violations],
                          passed_rules=passed, recommendations=recs)
        results.append(result)
    return {'rule_version': 'existing-cab-engine/partial-v1', 'groups': results, 'field_errors': errors}
