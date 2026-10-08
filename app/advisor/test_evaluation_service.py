"""Internal workflow from a parsed checklist row to a stored assessment."""
from __future__ import annotations

import httpx

from app.advisor.test_evaluation import EvidenceCapture, evaluate_test, from_checklist_record
from app.advisor.test_evaluation_store import EvaluationStore, StoredEvaluation


def evaluate_checklist_record(
    record: dict, *, cr_id: str, source_revision: str,
    captures: list[EvidenceCapture], store: EvaluationStore,
    context: str = "", client: httpx.Client | None = None,
) -> StoredEvaluation:
    source = from_checklist_record(
        record, cr_id=cr_id, source_revision=source_revision,
        captures=captures, context=context,
    )
    result = evaluate_test(source, client=client)
    return store.save(source, result)
