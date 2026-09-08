from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass

from app.impact.models import AnalysisSummary, ChangeRequest, ImpactResult


@dataclass(frozen=True)
class StoredAnalysis:
    result: ImpactResult
    request_hash: str
    idempotency_key: str | None


class AnalysisStore(ABC):
    """Persistence boundary for immutable impact-analysis audit records."""

    @abstractmethod
    def save(
        self,
        result: ImpactResult,
        crs: list[ChangeRequest],
        request_hash: str,
        idempotency_key: str | None,
        request_id: str | None,
    ) -> None:
        raise NotImplementedError

    @abstractmethod
    def get(self, analysis_id: str) -> StoredAnalysis | None:
        raise NotImplementedError

    @abstractmethod
    def get_by_idempotency_key(self, idempotency_key: str) -> StoredAnalysis | None:
        raise NotImplementedError

    @abstractmethod
    def list(self, limit: int = 20) -> list[AnalysisSummary]:
        raise NotImplementedError

