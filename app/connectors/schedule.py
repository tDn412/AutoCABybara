"""CR schedule for coordination checks, built from the GNOC records (demo data until the GNOC API exists)."""
from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone

from app.advisor.coordination import OfflineCoordination, ScheduledCR
from app.compat import gnoc_source
from app.connectors.dcim import Inventory
from app.text import msg

VN = timezone(timedelta(hours=7))


def _time(text: str) -> datetime | None:
    try:
        return datetime.strptime(str(text).strip(), '%d/%m/%Y %H:%M:%S').replace(tzinfo=VN)
    except ValueError:
        return None


def offline_coordination(inv: Inventory | None) -> OfflineCoordination | None:
    """Every GNOC CR with a valid window and at least one node, targets named as in the inventory."""
    if not gnoc_source.enabled() or not gnoc_source.MOCK_FILE.is_file():
        return None
    records = []
    for cr_id, record in json.loads(gnoc_source.MOCK_FILE.read_text(encoding='utf-8')).items():
        start, end = _time(record.get('start_at', '')), _time(record.get('end_at', ''))
        targets = []
        for node in record.get('nodes', []):
            resolved = inv.resolve(node['name'], node.get('ip', '')) if inv else {'id': None}
            targets.append(resolved['id'] or node['name'])
        if start and end and end > start and targets:
            records.append(ScheduledCR(cr_id=cr_id, start_at=start, end_at=end, targets=sorted(set(targets)),
                                       evidence_refs=[f'GNOC:{cr_id}:start_at', f'GNOC:{cr_id}:end_at', f'GNOC:{cr_id}:nodes']))
    return OfflineCoordination(source=gnoc_source.SOURCE_LABEL, version='gnoc-demo', scope=msg('connectors.schedule.scope_label'),
                               coverage_complete=True, records=records)  # GNOC is the system of record for CR schedules
