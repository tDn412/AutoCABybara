"""Append-only review overlays; raw source snapshots are never updated."""
import json
from datetime import datetime, timezone


class ReviewConflict(ValueError):
    pass


def initialize_review_store(db):
    db.executescript('''
        CREATE TABLE IF NOT EXISTS cab_review_events (
          snapshot_id TEXT NOT NULL, revision INTEGER NOT NULL,
          actor TEXT NOT NULL, actor_type TEXT NOT NULL, reason TEXT NOT NULL,
          kind TEXT NOT NULL, target TEXT NOT NULL, previous_value TEXT,
          new_value TEXT NOT NULL, created_at TEXT NOT NULL,
          PRIMARY KEY(snapshot_id, revision));
        CREATE TRIGGER IF NOT EXISTS cab_review_events_no_update
          BEFORE UPDATE ON cab_review_events BEGIN SELECT RAISE(ABORT, 'append-only audit'); END;
        CREATE TRIGGER IF NOT EXISTS cab_review_events_no_delete
          BEFORE DELETE ON cab_review_events BEGIN SELECT RAISE(ABORT, 'append-only audit'); END;
    ''')


def read_review(db, snapshot_id):
    events = []
    fields, steps, annotations, effects = {}, {}, {}, {}
    topology = None
    for row in db.execute('SELECT * FROM cab_review_events WHERE snapshot_id=? ORDER BY revision', (snapshot_id,)):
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
        elif item['kind'] == 'EFFECT_CONFIRM':
            effects[item['target']] = item['new_value']
        else:
            annotations[item['target']] = item['new_value']
    return {'revision': events[-1]['revision'] if events else 0, 'fields': fields,
            'steps': steps, 'annotations': annotations, 'events': events,
            'topology': topology, 'effects': effects}


def append_review(db, snapshot, *, expected_revision, actor, reason, kind, target, value, advisory=None):
    if not isinstance(expected_revision, int) or isinstance(expected_revision, bool):
        raise ValueError('Revision không hợp lệ.')
    if not isinstance(actor, str) or not 1 <= len(actor.strip()) <= 120:
        raise ValueError('Nhập tên người rà soát (khai báo tại máy).')
    if not isinstance(reason, str) or not 3 <= len(reason.strip()) <= 2000:
        raise ValueError('Lý do cần từ 3 đến 2000 ký tự.')
    db.execute('BEGIN IMMEDIATE')
    current = read_review(db, snapshot['snapshot_id'])
    if current['revision'] != expected_revision:
        raise ReviewConflict('Đã có người cập nhật. Tải lại bản rà soát.')
    step_ids = {step['uid'] for script in snapshot['parsed']['scripts'] for step in script.get('steps', [])}
    if kind in ('FIELD_CONFIRM', 'EFFECT_CONFIRM'):
        refs = value.get('evidence_refs') if isinstance(value, dict) else None
        if not isinstance(refs, list) or not refs or any(not isinstance(ref, str) or not ref.strip() for ref in refs):
            raise ValueError('Bằng chứng phải là danh sách tham chiếu không rỗng.')
    if kind == 'FIELD_CONFIRM':
        if not isinstance(target, str) or not target or not isinstance(value, dict) or not value.get('evidence_refs'):
            raise ValueError('Xác nhận trường cần giá trị và bằng chứng.')
        value = {**value, 'state': 'CONFIRMED', 'confirmed_by': actor.strip()}
        previous = current['fields'].get(target)
    elif kind == 'STEP_CORRECT':
        if target not in step_ids or not isinstance(value, dict) or not value:
            raise ValueError('Không tìm thấy bước nguồn.')
        if set(value) - {'phase', 'node', 'ip', 'action'}:
            raise ValueError('Không cho sửa lệnh hoặc nguồn gốc.')
        if any(not isinstance(v, str) or len(v) > 1000 for v in value.values()):
            raise ValueError('Giá trị sửa không hợp lệ.')
        if 'phase' in value and value['phase'] not in ('before', 'change', 'after', 'rollback', 'unknown', 'manual'):
            raise ValueError('Phase không hợp lệ.')
        previous = current['steps'].get(target)
        value = {**(previous or {}), **value}
    elif kind == 'TOPOLOGY_IMPORT':
        if not isinstance(value, dict) or not value.get('version') or not value.get('source'):
            raise ValueError('Topology cần version và nguồn.')
        previous = current['topology']
        target = 'topology'
    elif kind == 'EFFECT_CONFIRM':
        if target not in step_ids or not isinstance(value, dict):
            raise ValueError('Bước tác động không hợp lệ.')
        if value.get('value') not in ('NODE_UNAVAILABLE', 'OBSERVABILITY_ONLY', 'UNKNOWN') or not value.get('evidence_refs'):
            raise ValueError('Loại tác động cần bằng chứng xác nhận.')
        previous = current['effects'].get(target)
        value = {**value, 'state': 'CONFIRMED'}
    elif kind in ('ANNOTATION_ACCEPT', 'ANNOTATION_REJECT'):
        if not advisory or advisory.get('snapshot_id') != snapshot['snapshot_id']:
            raise ReviewConflict('Gợi ý thuộc phiên bản hồ sơ khác.')
        finding = next((f for f in advisory.get('findings', []) if f['id'] == target and f['origin'] == 'AUTOCAB_LLM'), None)
        if finding is None:
            raise ValueError('Không tìm thấy gợi ý LLM.')
        previous = current['annotations'].get(target)
        value = {'decision': 'ACCEPTED' if kind == 'ANNOTATION_ACCEPT' else 'REJECTED',
                 'advisory_id': advisory['advisory_id'], 'finding': finding}
    else:
        raise ValueError('Thao tác review không hợp lệ.')
    db.execute('INSERT INTO cab_review_events VALUES (?,?,?,?,?,?,?,?,?,?)', (
        snapshot['snapshot_id'], expected_revision + 1, actor.strip(), 'LOCAL_SELF_DECLARED',
        reason.strip(), kind, target, json.dumps(previous, ensure_ascii=False),
        json.dumps(value, ensure_ascii=False), datetime.now(timezone.utc).isoformat(),
    ))
    return read_review(db, snapshot['snapshot_id'])
