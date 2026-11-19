"""Append-only review overlays; raw source snapshots are never updated."""
import json

from app.text import msg


class ReviewConflict(ValueError):
    pass


def fold_review_events(rows):
    events = []
    fields, steps, annotations, effects = {}, {}, {}, {}
    topology = None
    coordination = None
    for row in rows:
        item = dict(row)
        item['previous_value'] = json.loads(item['previous_value']) if item['previous_value'] else None
        item['new_value'] = json.loads(item['new_value'])
        events.append(item)
        if item['kind'] == 'FIELD_CONFIRM':
            fields[item['target']] = item['new_value']
        elif item['kind'] == 'STEP_CORRECT':
            steps[item['target']] = item['new_value']
        elif item['kind'] == 'TOPOLOGY_IMPORT':
            topology = item['new_value']
        elif item['kind'] == 'COORDINATION_IMPORT':
            coordination = item['new_value']
        elif item['kind'] == 'EFFECT_CONFIRM':
            effects[item['target']] = item['new_value']
        else:
            annotations[item['target']] = item['new_value']
    return {'revision': events[-1]['revision'] if events else 0, 'fields': fields,
            'steps': steps, 'annotations': annotations, 'events': events,
            'topology': topology, 'effects': effects, 'coordination': coordination}


def prepare_review_event(snapshot, *, current, expected_revision, actor, reason, kind, target, value, advisory=None):
    if not isinstance(expected_revision, int) or isinstance(expected_revision, bool):
        raise ValueError(msg('compat.bo_review_store.invalid_revision'))
    if not isinstance(actor, str) or not 1 <= len(actor.strip()) <= 120:
        raise ValueError(msg('compat.bo_review_store.missing_actor'))
    if not isinstance(reason, str) or not 3 <= len(reason.strip()) <= 2000:
        raise ValueError(msg('compat.bo_review_store.invalid_reason_length'))
    if current['revision'] != expected_revision:
        raise ReviewConflict(msg('compat.bo_review_store.conflict_reload'))
    step_ids = {step['uid'] for script in snapshot['parsed']['scripts'] for step in script.get('steps', [])}
    if kind in ('FIELD_CONFIRM', 'EFFECT_CONFIRM'):
        refs = value.get('evidence_refs') if isinstance(value, dict) else None
        if not isinstance(refs, list) or not refs or any(not isinstance(ref, str) or not ref.strip() for ref in refs):
            raise ValueError(msg('compat.bo_review_store.evidence_required'))
    if kind == 'FIELD_CONFIRM':
        if not isinstance(target, str) or not target or not isinstance(value, dict) or not value.get('evidence_refs'):
            raise ValueError(msg('compat.bo_review_store.field_confirm_requires_evidence'))
        value = {**value, 'state': 'CONFIRMED', 'confirmed_by': actor.strip()}
        previous = current['fields'].get(target)
    elif kind == 'STEP_CORRECT':
        if target not in step_ids or not isinstance(value, dict) or not value:
            raise ValueError(msg('compat.bo_review_store.step_not_found'))
        if set(value) - {'phase', 'node', 'ip', 'action'}:
            raise ValueError(msg('compat.bo_review_store.step_fields_locked'))
        if any(not isinstance(v, str) or len(v) > 1000 for v in value.values()):
            raise ValueError(msg('compat.bo_review_store.invalid_step_value'))
        if 'phase' in value and value['phase'] not in ('before', 'change', 'after', 'rollback', 'unknown', 'manual'):
            raise ValueError(msg('compat.bo_review_store.invalid_phase'))
        previous = current['steps'].get(target)
        value = {**(previous or {}), **value}
    elif kind == 'TOPOLOGY_IMPORT':
        if not isinstance(value, dict) or not value.get('version') or not value.get('source'):
            raise ValueError(msg('compat.bo_review_store.topology_requires_version_source'))
        previous = current['topology']
        target = 'topology'
    elif kind == 'COORDINATION_IMPORT':
        from app.advisor.coordination import OfflineCoordination
        value = OfflineCoordination.model_validate(value).model_dump(mode='json')
        previous = current['coordination']
        target = 'coordination'
    elif kind == 'EFFECT_CONFIRM':
        if target not in step_ids or not isinstance(value, dict):
            raise ValueError(msg('compat.bo_review_store.invalid_effect_step'))
        if value.get('value') not in ('NODE_UNAVAILABLE', 'OBSERVABILITY_ONLY', 'UNKNOWN') or not value.get('evidence_refs'):
            raise ValueError(msg('compat.bo_review_store.effect_requires_evidence'))
        previous = current['effects'].get(target)
        value = {**value, 'state': 'CONFIRMED'}
    elif kind in ('ANNOTATION_ACCEPT', 'ANNOTATION_REJECT'):
        if not advisory or advisory.get('snapshot_id') != snapshot['snapshot_id']:
            raise ReviewConflict(msg('compat.bo_review_store.advisory_version_mismatch'))
        finding = next((f for f in advisory.get('findings', []) if f['id'] == target and f['origin'] == 'AUTOCAB_LLM'), None)
        if finding is None:
            raise ValueError(msg('compat.bo_review_store.annotation_not_found'))
        previous = current['annotations'].get(target)
        value = {'decision': 'ACCEPTED' if kind == 'ANNOTATION_ACCEPT' else 'REJECTED',
                 'advisory_id': advisory['advisory_id'], 'finding': finding}
    else:
        raise ValueError(msg('compat.bo_review_store.invalid_review_kind'))
    return {'revision': expected_revision + 1, 'actor': actor.strip(),
            'reason': reason.strip(), 'kind': kind, 'target': target,
            'previous_value': previous, 'new_value': value}
