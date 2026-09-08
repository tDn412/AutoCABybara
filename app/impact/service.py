from __future__ import annotations

import hashlib
import json
from uuid import NAMESPACE_URL, uuid5

from app.graph.repository import GraphRepository
from app.impact.audit import AnalysisStore
from app.impact.models import ChangeRequest, ImpactResult
from app.impact.propagation import ImpactPropagationEngine


class IdempotencyConflict(ValueError):
    pass


class ImpactAnalysisService:
    def __init__(self, graph_repository: GraphRepository, analysis_store: AnalysisStore) -> None:
        self.engine = ImpactPropagationEngine(graph_repository)
        self.analysis_store = analysis_store

    @staticmethod
    def request_hash(crs: list[ChangeRequest]) -> str:
        payload = [cr.model_dump(mode="json", exclude_none=False) for cr in crs]
        canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"))
        return hashlib.sha256(canonical.encode("utf-8")).hexdigest()

    def analyze(
        self,
        crs: list[ChangeRequest],
        idempotency_key: str | None,
        request_id: str | None,
    ) -> tuple[ImpactResult, bool]:
        fingerprint = self.request_hash(crs)
        if idempotency_key:
            previous = self.analysis_store.get_by_idempotency_key(idempotency_key)
            if previous:
                if previous.request_hash != fingerprint:
                    raise IdempotencyConflict(
                        "Idempotency-Key was already used for a different CR payload"
                    )
                return previous.result, True
            analysis_id = str(uuid5(NAMESPACE_URL, f"cloud-impact-lab:{idempotency_key}"))
        else:
            analysis_id = None

        result = self.engine.analyze_combined(crs, analysis_id=analysis_id)
        self.analysis_store.save(
            result=result,
            crs=crs,
            request_hash=fingerprint,
            idempotency_key=idempotency_key,
            request_id=request_id,
        )
        return result, False
