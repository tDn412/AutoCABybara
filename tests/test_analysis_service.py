from __future__ import annotations

from app.impact.audit import AnalysisStore, StoredAnalysis
from app.impact.models import AnalysisSummary, ChangeRequest, ImpactResult
from app.impact.service import IdempotencyConflict, ImpactAnalysisService


class InMemoryAnalysisStore(AnalysisStore):
    def __init__(self) -> None:
        self.records: dict[str, StoredAnalysis] = {}

    def save(
        self,
        result: ImpactResult,
        crs: list[ChangeRequest],
        request_hash: str,
        idempotency_key: str | None,
        request_id: str | None,
    ) -> None:
        self.records[result.analysis_id] = StoredAnalysis(result, request_hash, idempotency_key)

    def get(self, analysis_id: str) -> StoredAnalysis | None:
        return self.records.get(analysis_id)

    def get_by_idempotency_key(self, idempotency_key: str) -> StoredAnalysis | None:
        return next(
            (item for item in self.records.values() if item.idempotency_key == idempotency_key),
            None,
        )

    def list(self, limit: int = 20) -> list[AnalysisSummary]:
        return []


def cr(cr_id: str, host: str) -> ChangeRequest:
    return ChangeRequest(id=cr_id, action="REBOOT", target_type="HOST", target_id=host)


def test_idempotency_key_replays_the_original_analysis(graph_repository) -> None:
    store = InMemoryAnalysisStore()
    service = ImpactAnalysisService(graph_repository, store)
    request = cr("CR-001", "host:compute-17")

    first, first_replayed = service.analyze([request], "cab-request-001", "request-1")
    second, second_replayed = service.analyze([request], "cab-request-001", "request-2")

    assert first_replayed is False
    assert second_replayed is True
    assert first.analysis_id == second.analysis_id
    assert len(store.records) == 1


def test_idempotency_key_cannot_be_reused_for_different_payload(graph_repository) -> None:
    store = InMemoryAnalysisStore()
    service = ImpactAnalysisService(graph_repository, store)
    service.analyze([cr("CR-001", "host:compute-17")], "cab-request-001", "request-1")

    try:
        service.analyze([cr("CR-002", "host:compute-22")], "cab-request-001", "request-2")
    except IdempotencyConflict as error:
        assert "different CR payload" in str(error)
    else:
        raise AssertionError("Expected an idempotency conflict")


def test_requests_without_idempotency_keys_create_distinct_audit_records(graph_repository) -> None:
    store = InMemoryAnalysisStore()
    service = ImpactAnalysisService(graph_repository, store)
    request = cr("CR-001", "host:compute-17")

    first, _ = service.analyze([request], None, "request-1")
    second, _ = service.analyze([request], None, "request-2")

    assert first.analysis_id != second.analysis_id
    assert len(store.records) == 2

