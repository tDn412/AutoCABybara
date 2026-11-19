"""CR records as returned by the GNOC API.

Until the real connector exists the records come from a demo file shaped like the API
response (`fixtures/gnoc_api_mock.json`). `AUTOCAB_GNOC_SOURCE=off` disables it, so CR
folders fall back to screenshot transcriptions or BO-entered metadata.
"""
from __future__ import annotations

import json
import os
from pathlib import Path

from app.text import msg

MOCK_FILE = Path(__file__).parent / 'fixtures' / 'gnoc_api_mock.json'
SOURCE_LABEL = msg('compat.gnoc_source.source_label')


def enabled() -> bool:
    return os.getenv('AUTOCAB_GNOC_SOURCE', 'mock').strip().lower() != 'off'


def fetch_cr(cr_id: str) -> dict | None:
    """One CR record, or None when GNOC has no record for this id."""
    if not enabled() or not MOCK_FILE.is_file():
        return None
    record = json.loads(MOCK_FILE.read_text(encoding='utf-8')).get(cr_id)
    if record is None:
        return None
    return dict(record) | {'source': SOURCE_LABEL, 'mock': True}


def general_info(cr_id: str) -> dict | None:
    """The GNOC "Impact information" screen of a CR, in the fields of app.cr.brief.GeneralInfo."""
    record = fetch_cr(cr_id)
    if not record or not str(record.get('description', '')).strip():
        return None
    return {
        'title': record.get('title', ''), 'description': record['description'],
        'cr_start': record.get('start_at', ''), 'cr_end': record.get('end_at', ''),
        'exec_start': record.get('actual_start_at', ''), 'exec_end': record.get('actual_end_at', ''),
        'impact_level': record.get('impact', ''), 'service_impact': record.get('service_impact_flag', ''),
        'impact_type': record.get('impact_type', ''), 'process': record.get('process', ''), 'task': record.get('task', ''),
        'executor_unit': record.get('executor_unit', ''), 'executor': record.get('executor', ''),
        'creator': record.get('creator', ''), 'creator_unit': record.get('unit', ''),
    }
