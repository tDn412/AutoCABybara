from __future__ import annotations

import pytest


@pytest.fixture(autouse=True)
def isolate_runtime_storage(tmp_path, monkeypatch):
    """Lifespan tests must never open the developer's active databases."""
    for name, relative in {
        'AUTOCAB_CR_DB': 'autocab.db',
        'AUTOCAB_ADVISOR_DB': 'advisor.db',
        'AUTOCAB_TEST_EVALUATIONS_DB': 'test_evaluations.db',
        'AUTOCAB_ARTIFACT_DIR': 'artifacts',
        'AUTOCAB_CAB_DATA_DIR': 'cab',
    }.items():
        monkeypatch.setenv(name, str(tmp_path / relative))
