"""Measure current BO corpus coverage without inventing human confirmations."""
import argparse
from collections import Counter
from datetime import datetime, timezone
import importlib
import json
from pathlib import Path
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT.parent / 'cab-assistant' / 'cab_mock'  # legacy CAB Studio, outside the repo))
from app.advisor.cab_adapter import evaluate_confirmed_fields
from app.advisor.topology import OfflineTopology, resolve_target


def evaluate():
    server = importlib.import_module('server')
    rows = []
    # Never change the user's BO database or mark inferred nodes confirmed.
    with tempfile.TemporaryDirectory() as directory:
        original_data = server.DATA
        server.DATA = Path(directory)
        try:
            server.initialize()
            with server.connect() as db:
                ids = [row['id'] for row in db.execute('SELECT id FROM cr ORDER BY id')]
            for cr_id in ids:
                try:
                    detail = server.detail(cr_id)
                    steps = [step for mop in detail.get('mops', [detail['mop']]) for step in mop['steps']]
                    pairs = sorted({(s.get('node') or '', s.get('ip') or '') for s in steps if s.get('node')})
                    assets, invalid = [], 0
                    for index, (name, ip) in enumerate(pairs):
                        try:
                            asset = OfflineTopology.model_validate({'version': 'candidate', 'source': 'MOP only',
                                'assets': [{'id': str(index), 'name': name, 'ip': ip or None, 'confirmed': False}]}).assets[0]
                            assets.append(asset)
                        except ValueError:
                            invalid += 1
                    topo = OfflineTopology(version='candidate', source='Unconfirmed MOP candidates', assets=assets)
                    resolution = Counter(resolve_target({'name': s.get('node'), 'ip': s.get('ip')}, topo)['status'] for s in steps)
                    cab = evaluate_confirmed_fields({})
                    rows.append({'cr_id': cr_id, 'snapshot_id': detail['snapshot']['snapshot_id'],
                        'scripts': len(detail.get('mops', [detail['mop']])), 'steps': len(steps),
                        'phases': dict(Counter(s['phase'] for s in steps)), 'candidate_assets': len(assets),
                        'invalid_candidate_addresses': invalid, 'resolution': dict(resolution),
                        'cab_groups': {g['group']: g['status'] for g in cab['groups']},
                        'missing_confirmations': sorted({f for g in cab['groups'] for f in g['missing_fields']})})
                except Exception as exc:
                    rows.append({'cr_id': cr_id, 'error_type': type(exc).__name__})
        finally:
            server.DATA = original_data
    return {'generated_at': datetime.now(timezone.utc).isoformat(),
        'scope': 'Current BO folder corpus parsed afresh in a temporary database; no LLM calls',
        'limitations': ['Coverage only, not BO-validated accuracy',
            'MOP-derived candidates are unconfirmed; no authoritative dependency edges available',
            'No human confirmations are synthesized; production review database is not evaluated'],
        'cr_count': len(rows), 'errors': sum('error_type' in row for row in rows),
        'steps': sum(row.get('steps', 0) for row in rows), 'crs': rows}


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--output', required=True, type=Path)
    args = parser.parse_args()
    result = evaluate()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, ensure_ascii=False, indent=2) + '\n')
    print(json.dumps({key: result[key] for key in ('cr_count', 'errors', 'steps')}))
